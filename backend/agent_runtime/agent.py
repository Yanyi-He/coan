"""The agent loop: featurise → choose strategy → retrieve / call tools → stream → critique → (revise).

``SettlementAgent.run`` is a generator of ``AgentEvent`` so the web layer can
stream progress (plan, retrieval, tool calls, tokens) as Server-Sent Events.
The final ``done`` event carries the ``TurnResult`` that gets logged for
learning and off-policy evaluation.
"""

from __future__ import annotations

import re
import time
from collections.abc import Iterator, Sequence
from typing import Any

import numpy as np

from . import critic, prompts
from .features import featurize, top_intents
from .llm import LLM
from .policy import _BasePolicy
from .retrieval import HybridRetriever, rrf_fuse
from .schemas import SubQuestions
from .structured import StructuredOutputError, complete_json
from .tools import INTENT_TOOLS, TOOL_DESCRIPTIONS, ToolRegistry
from .types import AgentEvent, ChatMessage, Citation, Passage, TurnResult, UserContext

RETRIEVAL_ARMS = {"rag", "rag_tools", "decompose"}
CITE = re.compile(r"\[(\d+)\]")


def format_sources(passages: Sequence[Passage]) -> str:
    return "\n".join(f"[{i}] {p.title}\n{p.text}" for i, p in enumerate(passages, start=1))


class SettlementAgent:
    def __init__(
        self,
        *,
        llm: LLM,
        retriever: HybridRetriever,
        policy: _BasePolicy,
        tools: ToolRegistry | None = None,
        critic_threshold: float = 0.55,
        max_tokens: int = 1200,
        rng: np.random.Generator | None = None,
    ) -> None:
        self.llm = llm
        self.retriever = retriever
        self.policy = policy
        self.tools = tools or ToolRegistry()
        self.critic_threshold = critic_threshold
        self.max_tokens = max_tokens
        self.rng = rng or np.random.default_rng()

    # ------------------------------------------------------------------
    def run(self, query: str, history: Sequence[ChatMessage], ctx: UserContext) -> Iterator[AgentEvent]:
        started = time.perf_counter()
        usage = {"in": 0, "out": 0}
        steps: list[dict[str, Any]] = []

        x = featurize(query, list(history), ctx)
        decision = self.policy.select(x, self.rng)
        arm = decision.arm
        intents = top_intents(x)
        steps.append({"step": "plan", "arm": arm, "propensity": round(decision.propensity, 4), "intents": intents})
        yield AgentEvent(
            "plan", {"arm": arm, "propensity": decision.propensity, "intents": intents, "probs": decision.probs}
        )

        messages = [*list(history)[-6:], ChatMessage("user", query)]
        passages: list[Passage] = []

        if arm in RETRIEVAL_ARMS:
            if arm == "decompose":
                subqs = self._decompose(query, usage)
                steps.append({"step": "decompose", "subquestions": subqs})
                yield AgentEvent("subquestions", {"items": subqs})
                rankings = [self.retriever.search(q, k=3, lang=ctx.lang) for q in subqs]
                passages = [sp.passage for sp in rrf_fuse(rankings, limit=6)]
            else:
                k = 4 if arm == "rag" else 5
                passages = [sp.passage for sp in self.retriever.search(query, k=k, lang=ctx.lang)]
            steps.append({"step": "retrieve", "passages": [p.id for p in passages]})
            yield AgentEvent(
                "retrieval",
                {"sources": [{"n": i, "title": p.title, "doc": p.doc_slug} for i, p in enumerate(passages, start=1)]},
            )

            if arm == "rag_tools":
                for event, found in self._use_tools(query, x, passages, ctx, usage):
                    steps.append({"step": "tool", **event.data})
                    yield event
                    passages.extend(found)

            system = prompts.system_prompt(ctx, mode="grounded", sources=format_sources(passages))
        else:
            system = prompts.system_prompt(ctx, mode=arm)

        # Stream the draft answer.
        chunks: list[str] = []
        for chunk in self.llm.stream(system, messages, max_tokens=self.max_tokens):
            chunks.append(chunk)
            yield AgentEvent("token", {"text": chunk})
        answer = "".join(chunks).strip()
        usage["out"] += len(answer) // 3
        usage["in"] += len(system) // 4

        # Critique and, if needed, revise once (Reflexion-style self-correction).
        report = critic.evaluate(answer, passages, ignore=list(prompts.DISCLAIMER.values())) if passages else None
        revised = False
        if report is not None and report.score < self.critic_threshold:
            steps.append({"step": "critic", **report.as_dict(), "action": "revise"})
            fixed = self.llm.complete(
                system,
                [*messages, ChatMessage("assistant", answer), ChatMessage("user", prompts.REVISE.format(draft=answer))],
                max_tokens=self.max_tokens,
            )
            usage["in"] += fixed.input_tokens
            usage["out"] += fixed.output_tokens
            candidate = fixed.text.strip()
            if candidate:
                new_report = critic.evaluate(candidate, passages, ignore=list(prompts.DISCLAIMER.values()))
                if new_report.score >= report.score:
                    answer, report, revised = candidate, new_report, True
                    yield AgentEvent("replace", {"text": answer, "reason": "grounding"})
        elif report is not None:
            steps.append({"step": "critic", **report.as_dict(), "action": "accept"})

        cited = sorted({int(n) for n in CITE.findall(answer) if 0 < int(n) <= len(passages)})
        citations = [
            Citation(n, passages[n - 1].title, passages[n - 1].source_url, passages[n - 1].doc_slug) for n in cited
        ]
        yield AgentEvent("citations", {"items": [c.__dict__ for c in citations]})

        result = TurnResult(
            query=query,
            answer=answer,
            arm=arm,
            propensity=decision.propensity,
            action_probs=decision.probs,
            features=[float(v) for v in x],
            citations=citations,
            steps=steps,
            critic=report.as_dict() if report else {},
            revised=revised,
            latency_ms=int((time.perf_counter() - started) * 1000),
            input_tokens=usage["in"],
            output_tokens=usage["out"],
            policy_name=self.policy.name,
            policy_version=self.policy.version,
        )
        yield AgentEvent("done", {"result": result})

    # ------------------------------------------------------------------
    def _decompose(self, query: str, usage: dict[str, int]) -> list[str]:
        try:
            result = complete_json(
                self.llm, SubQuestions, prompts.DECOMPOSE, [ChatMessage("user", query)], max_tokens=300, max_repairs=1
            )
        except StructuredOutputError as exc:
            usage["in"] += exc.input_tokens
            usage["out"] += exc.output_tokens
            return [query]
        usage["in"] += result.input_tokens
        usage["out"] += result.output_tokens
        subqs = [q.strip() for q in result.value.subquestions if q.strip()][:3]
        return subqs or [query]

    def _use_tools(
        self, query: str, x: np.ndarray, passages: list[Passage], ctx: UserContext, usage: dict[str, int]
    ) -> Iterator[tuple[AgentEvent, list[Passage]]]:
        """One round of tool use. Tool-capable models choose; otherwise intents decide."""
        specs = [s for s in self.tools.specs() if s.name in TOOL_DESCRIPTIONS]
        if not specs:
            return
        calls: list[tuple[str, dict[str, Any]]] = []
        if self.llm.available:
            system = (
                prompts.system_prompt(ctx, mode="grounded", sources=format_sources(passages))
                + "\n\nBefore answering, call tools if COAN events, forum threads or mentors would help."
            )
            resp = self.llm.complete(system, [ChatMessage("user", query)], max_tokens=400, tools=specs)
            usage["in"] += resp.input_tokens
            usage["out"] += resp.output_tokens
            calls = [(c.name, c.arguments) for c in resp.tool_calls][:3]
        else:
            for intent in top_intents(x):
                calls.extend(INTENT_TOOLS.get(intent, []))
            calls = calls[:3]

        offset = len(passages)
        for name, args in calls:
            results = self.tools.call(name, args, lang=ctx.lang)
            found = [
                Passage(
                    id=f"tool:{name}:{i}",
                    doc_slug=f"coan:{name}",
                    title=r.get("title", name),
                    text=r.get("text", ""),
                    topic="coan",
                    lang=ctx.lang,
                    source_url=r.get("url", ""),
                )
                for i, r in enumerate(results)
                if "error" not in r and r.get("title")
            ]
            yield (
                AgentEvent(
                    "tool",
                    {"name": name, "arguments": args, "results": len(found), "first_n": offset + 1 if found else None},
                ),
                found,
            )
            offset += len(found)
