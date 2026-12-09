"""Stage 5: the panel. Model reviewers score in parallel and never see each other's output.

Each model reviewer is called once at temperature 0 by default. `runs` > 1 samples each reviewer that
many times at temperature 0.7 and keeps, per dimension, the median level and the spread between the
highest and lowest run (a spread of 2 or more is shown as "reviewers disagreed"); findings then come from
the run closest to the medians, so they match the scores. Measured on real runs (docs/AGENT-PLATFORM.md
§7.10), three runs at temperature 0 agreed exactly on 19 of 22 scores and never differed by more than one level,
so repeated sampling is an evaluation tool here, not a production default.
Every id a model cites is checked against the résumé; unknown ids are dropped.
"""

from __future__ import annotations

import re
import statistics
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field, create_model, model_validator

from ..harness import RunContext, SharedContext
from ..llm import OfflineLLM
from ..structured import StructuredOutputError
from . import prompts
from .fixtures import review_fixture
from .rubric import Reviewer, Rubric
from .schemas import Finding, PanelScore, ResumeIR, Review, ReviewReply, Score

DISAGREEMENT = 2
_INTERVIEW_RANK = {"no": 0, "maybe": 1, "yes": 2}


@lru_cache
def reply_schema(role: str, dimensions: tuple[str, ...]) -> type[ReviewReply]:
    """A ReviewReply whose dimension names are exactly this reviewer's, so the JSON schema the model sees
    lists them and validation rejects a reply that skips or invents one (and the repair loop fixes it)."""

    def every_dimension_once(reply: ReviewReply) -> ReviewReply:
        got = sorted(s.dimension for s in reply.scores)
        if got != sorted(dimensions):
            raise ValueError(f"score each of these dimensions exactly once: {', '.join(dimensions)}")
        return reply

    scored = create_model(
        f"Score_{role}",
        __base__=Score,
        dimension=(Literal[dimensions], ...),  # type: ignore[valid-type]
    )
    schema = create_model(
        f"ReviewReply_{role}",
        __base__=ReviewReply,
        scores=(list[scored], Field(min_length=len(dimensions), max_length=len(dimensions))),  # type: ignore[valid-type]
        __validators__={"every_dimension_once": model_validator(mode="after")(every_dimension_once)},
    )
    OfflineLLM.register_fixture(schema, review_fixture(dimensions, role))
    return schema


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


class _Refs:
    """What a reviewer may cite: bullet ids, section kinds and titles, or "document"."""

    def __init__(self, ir: ResumeIR) -> None:
        self.bullets = {p for p, _ in ir.bullets()}
        self.sections = {s.kind for s in ir.sections} | {s.title for s in ir.sections if s.title}
        self.text = _squash(ir.text())

    def ok(self, ref: str) -> bool:
        return ref in self.bullets or ref in self.sections or ref == "document"

    def clean_finding(self, f: Finding, role: str, n: int) -> Finding:
        quote = f.evidence_quote if f.evidence_quote and _squash(f.evidence_quote) in self.text else ""
        return f.model_copy(
            update={
                "id": f"{role}-{n}",
                "target": f.target if self.ok(f.target) else "document",
                "evidence_quote": quote,
            }
        )


def aggregate(role: str, version: str, replies: list[ReviewReply], refs: _Refs) -> Review:
    dims = [s.dimension for s in replies[0].scores]
    medians: dict[str, int] = {}
    scores = []
    for dim in dims:
        runs = [s for r in replies for s in r.scores if s.dimension == dim]
        values = [s.value for s in runs]
        med = int(statistics.median_low(values))
        medians[dim] = med
        chosen = next(s for s in runs if s.value == med)
        scores.append(
            PanelScore(
                dimension=dim,
                value=med,
                spread=max(values) - min(values),
                rationale=chosen.rationale,
                refs=[r for r in chosen.refs if refs.ok(r)],
            )
        )

    def distance(r: ReviewReply) -> int:
        return sum(abs(s.value - medians[s.dimension]) for s in r.scores)

    closest = min(replies, key=distance)
    votes = [_INTERVIEW_RANK[r.would_interview] for r in replies if r.would_interview]
    interview = None
    if votes:
        median_vote = int(statistics.median_low(votes))
        interview = next(k for k, v in _INTERVIEW_RANK.items() if v == median_vote)
    return Review(
        role=role,
        rubric_version=version,
        scores=scores,
        findings=[refs.clean_finding(f, role, i + 1) for i, f in enumerate(closest.findings)],
        would_interview=interview,  # type: ignore[arg-type]
        runs=len(replies),
    )


SAMPLING_TEMPERATURE = 0.7


def review_once(
    ctx: RunContext, reviewer: Reviewer, shared: SharedContext, schema: type[ReviewReply], temperature: float
) -> ReviewReply | None:
    try:
        return ctx.call_json(
            schema,
            shared.system,
            prompts.reviewer_task(reviewer),
            context=shared,
            profile="strong",
            agent=f"reviewer.{reviewer.role}",
            max_tokens=2500,
            temperature=temperature,
        )
    except StructuredOutputError:
        ctx.emit("guardrail", {"rule": "invalid_review", "action": "dropped_run", "role": reviewer.role})
        return None


def run_reviewer(
    ctx: RunContext, reviewer: Reviewer, version: str, ir: ResumeIR, shared: SharedContext, runs: int
) -> Review | None:
    schema = reply_schema(reviewer.role, tuple(reviewer.dimensions))
    temperature = 0.0 if runs <= 1 else SAMPLING_TEMPERATURE
    replies = [r for r in (review_once(ctx, reviewer, shared, schema, temperature) for _ in range(runs)) if r]
    if not replies:
        return None
    review = aggregate(reviewer.role, version, replies, _Refs(ir))
    ctx.emit(
        "reviewer.completed",
        {
            "role": review.role,
            "scores": {s.dimension: s.value for s in review.scores},
            "findings": len(review.findings),
        },
    )
    return review


def review_all(
    ctx: RunContext, rubric: Rubric, ir: ResumeIR, shared: SharedContext, *, runs: int, parallelism: int
) -> list[Review]:
    with ThreadPoolExecutor(max_workers=max(1, parallelism)) as pool:
        futures = [
            pool.submit(ctx.in_thread, run_reviewer, ctx, r, rubric.version, ir, shared, runs) for r in rubric.reviewers
        ]
        reviews = [f.result() for f in futures]  # re-raises BudgetExceeded from any reviewer
    return [r for r in reviews if r is not None]


class Disagreement(BaseModel):
    role: str
    dimension: str
    spread: int = Field(ge=DISAGREEMENT)


def disagreements(reviews: list[Review]) -> list[Disagreement]:
    return [
        Disagreement(role=r.role, dimension=s.dimension, spread=s.spread)
        for r in reviews
        for s in r.scores
        if s.spread >= DISAGREEMENT
    ]
