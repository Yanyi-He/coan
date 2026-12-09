"""The S3a pipeline: intake → analyze_jd → gap → fit → panel → chair (docs/AGENT-PLATFORM.md §7.3).

    ctx = RunContext(store, llm_for, Budget(...), lang="zh", inputs={"jd_text": ...},
                     resources={"read_resume": lambda: (data, "cv.pdf")})
    outcome = execute(ctx, STAGES)
    result = report(ctx.artifacts)

Inputs: jd_text (required), job_title (optional, from a posting on the site), continue_if_far (the
member chose to go on after a "far" fit), scoring_runs and parallelism (from settings).
The résumé comes from resources["read_resume"] (bytes, filename) or inputs["resume_text"].
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel

from ..harness import AwaitUser, RunContext, Stage, StageFailed
from ..structured import StructuredOutputError
from . import prompts
from .chair import chair
from .extract import ExtractionError, extract
from .gap import apply_semantic, fit, keyword_gap
from .panel import disagreements, review_all
from .parse import parse
from .redact import redact
from .rubric import load as load_rubric
from .rules import ats, writing
from .schemas import FitVerdict, GapAnalysis, Intake, JDAnalysis, PanelResult, RevisionPlan, SemanticMatches

MIN_REVIEWERS = 2
MAX_JD_CHARS = 12_000


def _squash(text: str) -> str:
    text = text.replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", text).strip().casefold()


# -- stages ----------------------------------------------------------------------------------
def intake(ctx: RunContext) -> Intake:
    if "resume_text" in ctx.inputs:
        text, hidden, truncated = str(ctx.inputs["resume_text"]), 0, False
    else:
        data, filename = ctx.resources["read_resume"]()
        try:
            extracted = extract(data, filename)
        except ExtractionError as exc:
            raise StageFailed(exc.code, str(exc)) from exc
        text, hidden = extracted.text, extracted.hidden_chars
        truncated = any(e.get("rule") == "truncated" for e in extracted.events)
        for event in extracted.events:
            ctx.emit("guardrail", {"rule": event["rule"], "action": "removed", "chars": event["chars"]})
    ir = parse(redact(text))
    if not ir.bullets():
        raise StageFailed("no_bullets", "No experience or project lines were found in the résumé.")
    return Intake(ir=ir, hidden_chars=hidden, truncated=truncated)


def analyze_jd(ctx: RunContext) -> JDAnalysis:
    jd_text = str(ctx.inputs["jd_text"])[:MAX_JD_CHARS]
    try:
        jd = ctx.call_json(
            JDAnalysis,
            prompts.analyze_jd(ctx.lang),
            prompts.jd_block(jd_text),
            profile="strong",
            agent="analyst",
            max_tokens=3000,
            temperature=0,
        )
    except StructuredOutputError as exc:
        raise StageFailed("jd_unreadable", "The job description could not be analysed.") from exc
    # Every requirement must quote the posting; a quote that is not in it was made up.
    haystack = _squash(jd_text)
    kept = [r for r in jd.requirements if r.quote and _squash(r.quote) in haystack]
    if len(kept) < len(jd.requirements):
        ctx.emit(
            "guardrail", {"rule": "jd_quote_missing", "action": "dropped", "count": len(jd.requirements) - len(kept)}
        )
    if not kept:
        raise StageFailed("jd_unreadable", "No requirement in the job description could be verified.")
    requirements = [
        r.model_copy(
            update={"id": f"r{i + 1}", "keywords": list(dict.fromkeys(k.strip() for k in r.keywords if k.strip()))}
        )
        for i, r in enumerate(kept)
    ]
    title = str(ctx.inputs.get("job_title") or "").strip() or jd.title
    return jd.model_copy(update={"requirements": requirements, "title": title})


def gap(ctx: RunContext) -> GapAnalysis:
    ir, jd = ctx.artifacts["intake"].ir, ctx.artifacts["analyze_jd"]  # type: ignore[attr-defined]
    result = keyword_gap(ir, jd)
    open_items = [i for i in result.items if i.bucket != "has"]
    if not open_items:
        return result
    try:
        matches = ctx.call_json(
            SemanticMatches,
            prompts.semantic_gap(),
            prompts.gap_input(ir, jd, open_items),
            profile="fast",
            agent="gap",
            max_tokens=1500,
            temperature=0,
        )
    except StructuredOutputError:
        ctx.emit("guardrail", {"rule": "semantic_gap", "action": "skipped"})
        return result
    result, rejected = apply_semantic(result, matches, ir, jd)
    if rejected:
        ctx.emit(
            "guardrail",
            {"rule": "semantic_upgrade", "action": "rejected", "count": len(rejected), "reasons": rejected[:15]},
        )
    return result


def fit_stage(ctx: RunContext) -> FitVerdict | AwaitUser:
    verdict = fit(ctx.artifacts["gap"], ctx.artifacts["analyze_jd"])  # type: ignore[arg-type]
    if verdict.verdict == "far" and not ctx.inputs.get("continue_if_far"):
        return AwaitUser("far_fit", {"fit": verdict.model_dump()})
    return verdict


def panel(ctx: RunContext) -> PanelResult:
    ir, jd = ctx.artifacts["intake"].ir, ctx.artifacts["analyze_jd"]  # type: ignore[attr-defined]
    rubric = load_rubric(jd.job_family)  # type: ignore[attr-defined]
    reviews = review_all(
        ctx,
        rubric,
        jd,  # type: ignore[arg-type]
        ir,
        str(ctx.inputs["jd_text"])[:MAX_JD_CHARS],
        runs=int(ctx.inputs.get("scoring_runs", 3)),
        parallelism=int(ctx.inputs.get("parallelism", 4)),
    )
    if len(reviews) < MIN_REVIEWERS:
        raise StageFailed("panel_incomplete", "Too few reviewers returned a valid review.")
    return PanelResult(
        rubric_version=rubric.version, reviews=reviews, ats=ats.analyse(ir, jd), writing=writing.check(ir)
    )  # type: ignore[arg-type]


def chair_stage(ctx: RunContext) -> RevisionPlan:
    a = ctx.artifacts
    return chair(ctx, a["intake"].ir, a["analyze_jd"], a["gap"], a["fit"], a["panel"])  # type: ignore[attr-defined,arg-type]


STAGES = (
    Stage("intake", Intake, intake),
    Stage("analyze_jd", JDAnalysis, analyze_jd),
    Stage("gap", GapAnalysis, gap),
    Stage("fit", FitVerdict, fit_stage),
    Stage("panel", PanelResult, panel),
    Stage("chair", RevisionPlan, chair_stage),
)
STAGE_NAMES = tuple(s.name for s in STAGES)


# -- report ----------------------------------------------------------------------------------
def report(artifacts: dict[str, BaseModel]) -> dict[str, Any]:
    """The member-facing result, built from whatever stages have finished."""
    out: dict[str, Any] = {}
    intake_a = artifacts.get("intake")
    if isinstance(intake_a, Intake):
        out["resume"] = {
            "sections": [{"kind": s.kind, "title": s.title} for s in intake_a.ir.sections],
            "bullets": dict(intake_a.ir.bullets()),
            "hidden_chars": intake_a.hidden_chars,
            "truncated": intake_a.truncated,
        }
    jd = artifacts.get("analyze_jd")
    gap_a = artifacts.get("gap")
    if isinstance(jd, JDAnalysis):
        buckets = {i.requirement_id: i for i in gap_a.items} if isinstance(gap_a, GapAnalysis) else {}
        out["job"] = {
            "title": jd.title,
            "family": jd.job_family,
            "requirements": [
                {
                    **r.model_dump(include={"id", "kind", "text", "quote", "keywords", "weight"}),
                    "bucket": buckets[r.id].bucket if r.id in buckets else None,
                    "support": buckets[r.id].support if r.id in buckets else [],
                    "matched_by": buckets[r.id].matched_by if r.id in buckets else None,
                }
                for r in jd.requirements
            ],
        }
    if isinstance(artifacts.get("fit"), FitVerdict):
        out["fit"] = artifacts["fit"].model_dump()
    p = artifacts.get("panel")
    if isinstance(p, PanelResult):
        out["panel"] = {**p.model_dump(), "disagreements": [d.model_dump() for d in disagreements(p.reviews)]}
    if isinstance(artifacts.get("chair"), RevisionPlan):
        out["plan"] = artifacts["chair"].model_dump()
    return out
