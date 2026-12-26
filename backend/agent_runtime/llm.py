"""LLM provider abstraction: Anthropic, any OpenAI-compatible endpoint, or offline."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any, ClassVar, Protocol

from . import prompts
from .retrieval import best_sentences
from .text import is_chinese
from .types import ChatMessage, LLMResponse, Passage, ToolCall


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]


class LLM(Protocol):
    name: str
    available: bool

    def complete(
        self,
        system: str,
        messages: Sequence[ChatMessage | dict[str, Any]],
        *,
        max_tokens: int = 800,
        tools: Sequence[ToolSpec] | None = None,
        timeout: float | None = None,
    ) -> LLMResponse: ...

    def stream(
        self,
        system: str,
        messages: Sequence[ChatMessage | dict[str, Any]],
        *,
        max_tokens: int = 1200,
        timeout: float | None = None,
    ) -> Iterator[str]: ...

    def translate(self, text: str, target: str) -> str: ...


class StructuredLLM(LLM, Protocol):
    """Providers that can constrain a reply to JSON. `complete_json` falls back to `complete` otherwise."""

    def complete_structured(
        self,
        system: str,
        messages: Sequence[ChatMessage | dict[str, Any]],
        *,
        schema_name: str,
        json_schema: dict[str, Any],
        max_tokens: int = 2000,
        temperature: float | None = None,
        timeout: float | None = None,
    ) -> LLMResponse: ...


def _as_dicts(messages: Sequence[ChatMessage | dict[str, Any]]) -> list[dict[str, Any]]:
    return [m if isinstance(m, dict) else {"role": m.role, "content": m.content} for m in messages]


# ---------------------------------------------------------------------------
# Anthropic
# ---------------------------------------------------------------------------
class AnthropicLLM:
    available = True

    def __init__(self, *, api_key: str, model: str) -> None:
        import anthropic  # imported lazily so the runtime works without the SDK installed

        # No SDK retries: agent_runtime.gateway retries within the run's budget and deadline.
        self.client = anthropic.Anthropic(api_key=api_key, max_retries=0, timeout=60)
        self.model = model
        self.name = f"anthropic:{model}"

    def complete(
        self,
        system: str,
        messages: Sequence[ChatMessage | dict[str, Any]],
        *,
        max_tokens: int = 800,
        tools: Sequence[ToolSpec] | None = None,
        timeout: float | None = None,
    ) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": _as_dicts(messages),
        }
        if tools:
            kwargs["tools"] = [
                {"name": t.name, "description": t.description, "input_schema": t.parameters} for t in tools
            ]
        resp = self._client(timeout).messages.create(**kwargs)
        text = "".join(block.text for block in resp.content if block.type == "text")
        calls = [
            ToolCall(block.id, block.name, dict(block.input)) for block in resp.content if block.type == "tool_use"
        ]
        return LLMResponse(text, calls, *self._usage(resp.usage))

    def _client(self, timeout: float | None) -> Any:
        return self.client.with_options(timeout=timeout) if timeout else self.client

    @staticmethod
    def _usage(usage: Any) -> tuple[int, int, str, int]:
        """(input incl. cache reads and writes, output, finish placeholder, cache reads)."""
        read = getattr(usage, "cache_read_input_tokens", 0) or 0
        written = getattr(usage, "cache_creation_input_tokens", 0) or 0
        return usage.input_tokens + read + written, usage.output_tokens, "", read

    def complete_structured(
        self,
        system: str,
        messages: Sequence[ChatMessage | dict[str, Any]],
        *,
        schema_name: str,
        json_schema: dict[str, Any],
        max_tokens: int = 2000,
        temperature: float | None = None,
        timeout: float | None = None,
    ) -> LLMResponse:
        """Forces a single tool call whose input schema is the target schema; returns its input as JSON text."""
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": _as_dicts(messages),
            "tools": [{"name": schema_name, "description": "Return the result.", "input_schema": json_schema}],
            "tool_choice": {"type": "tool", "name": schema_name},
        }
        if temperature is not None:
            kwargs["temperature"] = temperature
        resp = self._client(timeout).messages.create(**kwargs)
        payload = next((dict(b.input) for b in resp.content if b.type == "tool_use"), None)
        text = json.dumps(payload, ensure_ascii=False) if payload is not None else ""
        finish = "length" if resp.stop_reason == "max_tokens" else "stop"
        tokens_in, tokens_out, _, cached = self._usage(resp.usage)
        return LLMResponse(text, [], tokens_in, tokens_out, finish, cached)

    def stream(
        self,
        system: str,
        messages: Sequence[ChatMessage | dict[str, Any]],
        *,
        max_tokens: int = 1200,
        timeout: float | None = None,
    ) -> Iterator[str]:
        with self._client(timeout).messages.stream(
            model=self.model, max_tokens=max_tokens, system=system, messages=_as_dicts(messages)
        ) as stream:
            yield from stream.text_stream

    def tool_result_messages(self, response: LLMResponse, results: dict[str, str]) -> list[dict[str, Any]]:
        assistant = {
            "role": "assistant",
            "content": [
                *([{"type": "text", "text": response.text}] if response.text else []),
                *[{"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments} for c in response.tool_calls],
            ],
        }
        user = {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": cid, "content": out} for cid, out in results.items()],
        }
        return [assistant, user]

    def translate(self, text: str, target: str) -> str:
        lang = "Simplified Chinese" if target == "zh" else "English"
        resp = self.complete(prompts.TRANSLATE.format(target=lang), [ChatMessage("user", text)], max_tokens=2000)
        return resp.text.strip()


def _cached_tokens(usage: dict[str, Any]) -> int:
    """Prompt-cache hits: DeepSeek reports prompt_cache_hit_tokens, OpenAI prompt_tokens_details.cached_tokens."""
    if "prompt_cache_hit_tokens" in usage:
        return int(usage.get("prompt_cache_hit_tokens") or 0)
    return int((usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)


# ---------------------------------------------------------------------------
# OpenAI-compatible (DeepSeek, vLLM, Ollama, Azure OpenAI, ...)
# ---------------------------------------------------------------------------
class OpenAICompatibleLLM:
    available = True

    def __init__(
        self, *, base_url: str, api_key: str, model: str, extra_body: dict[str, Any] | None = None, timeout: float = 60
    ) -> None:
        import httpx

        self.http = httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            headers={"Authorization": f"Bearer {api_key}"} if api_key else {},
        )
        self.model = model
        self.name = f"openai:{model}"
        # Provider-specific request fields, e.g. DeepSeek's {"thinking": {"type": "disabled"}}
        self.extra_body = dict(extra_body or {})

    def _payload(self, system: str, messages: Sequence[ChatMessage | dict[str, Any]], max_tokens: int) -> dict:
        return {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": 0.2,
            "messages": [{"role": "system", "content": system}, *_as_dicts(messages)],
            **self.extra_body,
        }

    def complete(
        self,
        system: str,
        messages: Sequence[ChatMessage | dict[str, Any]],
        *,
        max_tokens: int = 800,
        tools: Sequence[ToolSpec] | None = None,
        timeout: float | None = None,
    ) -> LLMResponse:
        payload = self._payload(system, messages, max_tokens)
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {"name": t.name, "description": t.description, "parameters": t.parameters},
                }
                for t in tools
            ]
        data = self._post(payload, timeout)
        msg = data["choices"][0]["message"]
        calls = [
            ToolCall(c["id"], c["function"]["name"], json.loads(c["function"]["arguments"] or "{}"))
            for c in msg.get("tool_calls") or []
        ]
        usage = data.get("usage") or {}
        return LLMResponse(
            msg.get("content") or "",
            calls,
            usage.get("prompt_tokens", 0),
            usage.get("completion_tokens", 0),
            data["choices"][0].get("finish_reason") or "",
            _cached_tokens(usage),
        )

    def _post(self, payload: dict[str, Any], timeout: float | None) -> dict[str, Any]:
        kwargs: dict[str, Any] = {"json": payload}
        if timeout:
            kwargs["timeout"] = timeout
        return self.http.post("/chat/completions", **kwargs).raise_for_status().json()

    def complete_structured(
        self,
        system: str,
        messages: Sequence[ChatMessage | dict[str, Any]],
        *,
        schema_name: str,
        json_schema: dict[str, Any],
        max_tokens: int = 2000,
        temperature: float | None = None,
        timeout: float | None = None,
    ) -> LLMResponse:
        """JSON mode. The schema itself travels in the prompt (see structured.schema_instructions)."""
        payload = {**self._payload(system, messages, max_tokens), "response_format": {"type": "json_object"}}
        if temperature is not None:
            payload["temperature"] = temperature
        data = self._post(payload, timeout)
        choice = data["choices"][0]
        usage = data.get("usage") or {}
        return LLMResponse(
            choice["message"].get("content") or "",
            [],
            usage.get("prompt_tokens", 0),
            usage.get("completion_tokens", 0),
            choice.get("finish_reason") or "",
            _cached_tokens(usage),
        )

    def stream(
        self,
        system: str,
        messages: Sequence[ChatMessage | dict[str, Any]],
        *,
        max_tokens: int = 1200,
        timeout: float | None = None,
    ) -> Iterator[str]:
        payload = {**self._payload(system, messages, max_tokens), "stream": True}
        with self.http.stream("POST", "/chat/completions", json=payload, timeout=timeout or self.http.timeout) as resp:
            resp.raise_for_status()
            for line in resp.iter_lines():
                if not line.startswith("data:") or line.strip() == "data: [DONE]":
                    continue
                delta = json.loads(line[5:])["choices"][0].get("delta", {})
                if delta.get("content"):
                    yield delta["content"]

    def tool_result_messages(self, response: LLMResponse, results: dict[str, str]) -> list[dict[str, Any]]:
        assistant = {
            "role": "assistant",
            "content": response.text or None,
            "tool_calls": [
                {
                    "id": c.id,
                    "type": "function",
                    "function": {"name": c.name, "arguments": json.dumps(c.arguments, ensure_ascii=False)},
                }
                for c in response.tool_calls
            ],
        }
        return [assistant, *({"role": "tool", "tool_call_id": cid, "content": out} for cid, out in results.items())]

    def translate(self, text: str, target: str) -> str:
        lang = "Simplified Chinese" if target == "zh" else "English"
        return self.complete(
            prompts.TRANSLATE.format(target=lang), [ChatMessage("user", text)], max_tokens=2000
        ).text.strip()


# ---------------------------------------------------------------------------
# Offline: deterministic, extractive. Keeps dev, CI and demos working without keys.
# ---------------------------------------------------------------------------
_SOURCE_BLOCK = re.compile(r"\[(\d+)\] (.+?)\n(.*?)(?=\n\[\d+\] |\Z)", re.S)
_SPLIT = re.compile(r"[?？]|以及|同时|还有|另外|\band also\b|\bas well as\b|\band\b", re.I)


class OfflineLLM:
    """Builds answers by extracting the most relevant sentences from the provided sources."""

    name = model = "offline"
    available = False  # signals callers (e.g. translation) that no generative model is configured

    # Deterministic structured replies, keyed by schema: factory(system, messages) -> dict or model instance.
    # Registered by the module that defines the schema, so every pipeline runs end to end without a key.
    _fixtures: ClassVar[dict[type, Callable[[str, Sequence[ChatMessage | dict[str, Any]]], Any]]] = {}

    @classmethod
    def register_fixture(
        cls, schema: type, factory: Callable[[str, Sequence[ChatMessage | dict[str, Any]]], Any]
    ) -> None:
        cls._fixtures[schema] = factory

    @classmethod
    def fixture_for(cls, schema: type) -> Callable[[str, Sequence[ChatMessage | dict[str, Any]]], Any] | None:
        return cls._fixtures.get(schema)

    def complete(
        self,
        system: str,
        messages: Sequence[ChatMessage | dict[str, Any]],
        *,
        max_tokens: int = 800,
        tools: Sequence[ToolSpec] | None = None,
        timeout: float | None = None,
    ) -> LLMResponse:
        query = _last_user(messages)
        if '"subquestions"' in system:
            return LLMResponse(json.dumps({"subquestions": split_subquestions(query)}, ensure_ascii=False))
        return LLMResponse(self._compose(system, query))

    def stream(
        self,
        system: str,
        messages: Sequence[ChatMessage | dict[str, Any]],
        *,
        max_tokens: int = 1200,
        timeout: float | None = None,
    ) -> Iterator[str]:
        text = self._compose(system, _last_user(messages))
        yield from re.findall(r"\S+\s*|\s+", text)

    def translate(self, text: str, target: str) -> str:
        return text

    def _compose(self, system: str, query: str) -> str:
        zh = "Simplified Chinese" in system or is_chinese(query)
        if "ONE short clarifying question" in system:
            return (
                "为了给你更准确的答案，想先确认一下：你目前在哪个省份、是什么身份（例如永久居民、工签或学签）？"
                if zh
                else "To give you an accurate answer: which province are you in, and what is your status "
                "(for example permanent resident, work permit or study permit)?"
            )
        if "Sources:" not in system:
            return (
                "你好！我是 COAN 落地助手，可以回答关于身份、医疗、银行、租房、找工作和报税等问题。"
                if zh
                else "Hi! I'm COAN Settle. Ask me about status, health care, banking, renting, jobs or taxes."
            )
        sources = system.split("Sources:", 1)[1]
        lines = []
        for i, (n, title, body) in enumerate(_SOURCE_BLOCK.findall(sources)):
            passage = Passage(id=n, doc_slug=n, title=title, text=body.strip(), topic="", lang="")
            picked = best_sentences(query, passage, n=3 if i == 0 else 2)
            if picked:
                lines.append(f"{' '.join(picked)} [{n}]")
            if len(lines) == 3:
                break
        if not lines:
            return (
                "资料库里暂时没有这个问题的可靠信息。建议到论坛提问，或参加近期的 COAN 咨询活动。"
                if zh
                else "I couldn't find reliable information on this in our library yet. Try asking in the "
                "forum or at an upcoming COAN info session."
            )
        intro = "根据我们整理的资料：" if zh else "Here's what our guides say:"
        outro = prompts.DISCLAIMER["zh" if zh else "en"]
        return intro + "\n\n" + "\n\n".join(lines) + "\n\n" + outro


def split_subquestions(query: str) -> list[str]:
    """Offline stand-in for decomposition: split on question marks and conjunctions."""
    parts = [p.strip(" ,，。.;；") for p in _SPLIT.split(query)]
    return [p for p in parts if len(p) >= 4][:3] or [query]


def _last_user(messages: Sequence[ChatMessage | dict[str, Any]]) -> str:
    for m in reversed(_as_dicts(messages)):
        if m["role"] == "user" and isinstance(m["content"], str):
            return m["content"]
    return ""


def build_llm(
    provider: str,
    *,
    model: str,
    anthropic_key: str = "",
    openai_base_url: str = "",
    openai_key: str = "",
    extra_body: dict[str, Any] | None = None,
) -> LLM:
    if provider in {"auto", "anthropic"} and anthropic_key:
        return AnthropicLLM(api_key=anthropic_key, model=model)
    if provider in {"auto", "openai"} and openai_base_url:
        return OpenAICompatibleLLM(base_url=openai_base_url, api_key=openai_key, model=model, extra_body=extra_body)
    return OfflineLLM()
