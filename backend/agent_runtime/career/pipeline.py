"""The pipeline (docs/AGENT-PLATFORM.md §7.3), in two parts.

STAGES, the review:          intake → analyze_jd → gap → fit → panel → chair
TAILOR_STAGES, on request:   select → rewrite (rewrite → gates → final read, looped) → confirm

The second part starts only when the member asks for it, after they have answered the chair's questions.
"confirm" pauses the run; the member's decisions are applied by finalize.py without a worker.

    ctx = RunContext(store, llm_for, Budget(...), lang="zh", inputs={"jd_text": ...},
                     resources={"read_resume": lambda: (data, "cv.pdf")})
    outcome = execute(ctx, STAGES)
    result = report(ctx.artifacts)

Inputs: jd_text (required), job_title and jd_source="posting" (the job is a posting on the site),
continue_if_far (the member chose to go on after a "far" fit), and from settings scoring_runs,
parallelism and warm_cache. The résumé comes from resources["read_resume"] (bytes, filename) or
inputs["resume_text"]. resources["memo"] (optional, get/set) caches the analysis of site postings,
which are public and shared by every member who reviews against them. resources["keep_contacts"] (optional)
receives the Vault with the contact details taken out of the résumé; without it they are discarded.
For tailoring: facts (the member's confirmed facts, as Fact dicts), max_pages, and the preset's rewrite_loops and
rewrite_scope (presets.py).
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from ..harness import AwaitUser, RunContext, SharedContext, Stage, StageFailed, prompt_id
from ..structured import StructuredOutputError
from . import prompts
from .chair import chair
from .extract import ExtractionError, extract
from .gap import apply_attested, apply_semantic, fit, keyword_gap, open_requirements
from .panel import disagreements, review_all
from .parse import parse
from .redact import bind_vault, redact_with_vault
from .rubric import load as load_rubric
from .rules import ats, writing
from .rules.truth import Sources
from .schemas import (
    Fact,
    FinalResume,
    FitVerdict,
    GapAnalysis,
    Intake,
    JDAnalysis,
    PanelResult,
    ResumeIR,
    RevisionPlan,
    Selection,
    SemanticMatches,
    Tailored,
)
from .shortlist import select
from .tailor import Loop, tailor

MIN_REVIEWERS = 2
MAX_JD_CHARS = 12_000
MEMO_SECONDS = 7 * 24 * 3600


def _squash(text: str) -> str:
    text = text.replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", text).strip().casefold()


def facts_in(inputs: dict[str, Any]) -> list[Fact]:
    return [Fact.model_validate(f) for f in inputs.get("facts") or []]


def facts_of(ctx: RunContext) -> list[Fact]:
    return facts_in(ctx.inputs)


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
    redacted = redact_with_vault(text)
    ir = parse(redacted.text)
    if "keep_contacts" in ctx.resources:
        ctx.resources["keep_contacts"](bind_vault(ir, redacted))
    if not ir.bullets():
        raise StageFailed("no_bullets", "No experience or project lines were found in the résumé.")
    return Intake(ir=ir, hidden_chars=hidden, truncated=truncated, personal=redacted.personal)


def _jd_memo_key(ctx: RunContext, system: str, jd_text: str) -> str | None:
    if ctx.inputs.get("jd_source") != "posting" or "memo" not in ctx.resources:
        return None
    model = ctx.llm("strong").model
    digest = hashlib.sha256(f"{prompt_id(system, '')}|{model}|{ctx.lang}|{jd_text}".encode()).hexdigest()
    return f"career:jd:{digest[:40]}"


def analyze_jd(ctx: RunContext) -> JDAnalysis:
    jd_text = str(ctx.inputs["jd_text"])[:MAX_JD_CHARS]
    system = prompts.analyze_jd(ctx.lang)
    memo_key = _jd_memo_key(ctx, system, jd_text)
    cached = ctx.resources["memo"].get(memo_key) if memo_key else None
    if cached is not None:
        jd = JDAnalysis.model_validate(cached)
        ctx.emit("memo.hit", {"stage": "analyze_jd"})
    else:
        try:
            jd = ctx.call_json(
                JDAnalysis,
                system,
                "",
                data=prompts.jd_block(jd_text),
                profile="strong",
                agent="analyst",
                max_tokens=3000,
                temperature=0,
            )
        except StructuredOutputError as exc:
            raise StageFailed("jd_unreadable", "The job description could not be analysed.") from exc
        if memo_key:
            ctx.resources["memo"].set(memo_key, jd.model_dump(mode="json"), MEMO_SECONDS)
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


def panel_context(ctx: RunContext) -> SharedContext:
    """The turns every later call opens with (see prompts.panel_context); built once per run."""
    ir, jd = ctx.artifacts["intake"].ir, ctx.artifacts["analyze_jd"]  # type: ignore[attr-defined]
    jd_text = str(ctx.inputs["jd_text"])[:MAX_JD_CHARS]
    return ctx.shared("panel", prompts.panel_system(ctx.lang), prompts.panel_context(ir, jd, jd_text))  # type: ignore[arg-type]


def gap(ctx: RunContext) -> GapAnalysis:
    ir, jd = ctx.artifacts["intake"].ir, ctx.artifacts["analyze_jd"]  # type: ignore[attr-defined]
    facts = facts_of(ctx)
    result = apply_attested(keyword_gap(ir, jd), ir, jd, facts)
    open_items = open_requirements(result, ir, jd, facts)
    if not open_items:
        return result
    shared = panel_context(ctx)
    try:
        matches = ctx.call_json(
            SemanticMatches,
            shared.system,
            prompts.gap_task(),
            data=prompts.open_requirements(open_items),
            context=shared,
            profile="fast",
            agent="gap",
            max_tokens=1500,
            temperature=0,
        )
    except StructuredOutputError:
        ctx.emit("guardrail", {"rule": "semantic_gap", "action": "skipped"})
        return result
    result, rejected = apply_semantic(result, matches, ir, jd, facts)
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


def checked_advice(ctx: RunContext, ir: Any) -> Callable[[str], str]:
    """Check advice before saving or reusing it. Permit small editorial counts, as in the eval."""

    def numbers(text: str) -> set[str]:
        return {n.replace(",", "") for n in re.findall(r"\d+(?:[.,]\d+)*", text)}

    allowed = numbers(ir.text()) | numbers(ctx.inputs["jd_text"]) | {str(i) for i in range(13)}

    def check(text: str) -> str:
        if numbers(text) <= allowed:
            return text
        ctx.emit("guardrail", {"rule": "advice_number", "action": "withheld", "count": 1})
        return (
            "请只填写自己能确认的数字，无法核实时保留原文。"
            if ctx.lang == "zh"
            else "Use only figures you can verify. Otherwise keep the original wording."
        )

    return check


def panel(ctx: RunContext) -> PanelResult:
    ir, jd = ctx.artifacts["intake"].ir, ctx.artifacts["analyze_jd"]  # type: ignore[attr-defined]
    rubric = load_rubric(jd.job_family)  # type: ignore[attr-defined]
    shared = panel_context(ctx)
    ctx.warm(shared, profile="strong")  # the reviewers start together: the prefix must be cached before them
    reviews = review_all(
        ctx,
        rubric,
        ir,
        shared,
        runs=int(ctx.inputs.get("scoring_runs", 1)),
        parallelism=int(ctx.inputs.get("parallelism", 4)),
    )
    if len(reviews) < MIN_REVIEWERS:
        raise StageFailed("panel_incomplete", "Too few reviewers returned a valid review.")
    check = checked_advice(ctx, ir)
    for review in reviews:
        for finding in review.findings:
            finding.issue = check(finding.issue)
            finding.suggestion = check(finding.suggestion)
        for score in review.scores:
            score.rationale = check(score.rationale)
    return PanelResult(
        rubric_version=rubric.version, reviews=reviews, ats=ats.analyse(ir, jd), writing=writing.check(ir)
    )  # type: ignore[arg-type]


def chair_stage(ctx: RunContext) -> RevisionPlan:
    a = ctx.artifacts
    ir = a["intake"].ir  # type: ignore[attr-defined]
    plan = chair(ctx, panel_context(ctx), ir, a["analyze_jd"], a["gap"], a["fit"], a["panel"])  # type: ignore[arg-type]
    check = checked_advice(ctx, ir)
    plan.summary = check(plan.summary)
    for item in plan.items:
        item.rationale = check(item.rationale)
    plan.metric_requests = [m for m in plan.metric_requests if check(m.question) == m.question]
    plan.attest_requests = [r for r in plan.attest_requests if check(r.question) == r.question]
    return plan


STAGES = (
    Stage("intake", Intake, intake),
    Stage("analyze_jd", JDAnalysis, analyze_jd),
    Stage("gap", GapAnalysis, gap),
    Stage("fit", FitVerdict, fit_stage),
    Stage("panel", PanelResult, panel),
    Stage("chair", RevisionPlan, chair_stage),
)
STAGE_NAMES = tuple(s.name for s in STAGES)


def select_stage(ctx: RunContext) -> Selection:
    a = ctx.artifacts
    return select(ctx, panel_context(ctx), a["intake"].ir, a["analyze_jd"])  # type: ignore[attr-defined,arg-type]


def sources_from(artifacts: dict[str, BaseModel], facts: list[Fact]) -> Sources:
    ir, jd, gap_a = artifacts["intake"].ir, artifacts["analyze_jd"], artifacts["gap"]  # type: ignore[attr-defined]
    return Sources(ir, jd, facts, gap_a)  # type: ignore[arg-type]


def rewrite_stage(ctx: RunContext) -> Tailored:
    a = ctx.artifacts
    loop = Loop(
        ctx=ctx,
        ir=a["intake"].ir,  # type: ignore[attr-defined]
        jd=a["analyze_jd"],  # type: ignore[arg-type]
        plan=a["chair"],  # type: ignore[arg-type]
        selection=a["select"],  # type: ignore[arg-type]
        sources=sources_from(a, facts_of(ctx)),
        shared=panel_context(ctx),
    )
    return tailor(loop)


def confirm_stage(ctx: RunContext) -> AwaitUser:
    """Always pauses. The artifact of this stage is written when the member's decisions arrive (finalize.py)."""
    offered: Tailored = ctx.artifacts["rewrite"]  # type: ignore[assignment]
    return AwaitUser("changes", {"changes": len(offered.changes)})


TAILOR_STAGES = (
    Stage("select", Selection, select_stage),
    Stage("rewrite", Tailored, rewrite_stage),
    Stage("confirm", FinalResume, confirm_stage),
)
TAILOR_STAGE_NAMES = tuple(s.name for s in TAILOR_STAGES)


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
            "personal": intake_a.personal,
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
    tailored = artifacts.get("rewrite")
    selection = artifacts.get("select")
    if isinstance(tailored, Tailored) and isinstance(selection, Selection) and isinstance(intake_a, Intake):
        out["tailored"] = tailored_report(intake_a.ir, selection, tailored)
    if isinstance(artifacts.get("confirm"), FinalResume):
        out["final"] = artifacts["confirm"].model_dump(exclude={"new_facts"})
    return out


def tailored_report(ir: ResumeIR, selection: Selection, tailored: Tailored) -> dict[str, Any]:
    """What the member decides on. Flags and scores stay out: they are for the run's record."""
    gates = tailored.gates
    return {
        "changes": [c.model_dump(exclude={"plan_item_ids", "support"}) for c in tailored.changes],
        "dropped": [d.model_dump() for d in tailored.dropped],
        "hidden": selection.with_decision("hide"),
        "pages_before": selection.pages_before,
        "pages_after": selection.pages_after,
        "title_changes": [t.model_dump() for t in gates.title_changes],
        "audits": [a.model_dump() for a in tailored.audits],
        "ats_before": gates.ats_before.overall,
        "ats_after": gates.ats_after.overall,
        "ats_drops": gates.ats_drops,
        "unplaced_keywords": tailored.unplaced_keywords,
        "questions": [q.model_dump() for q in tailored.questions],
        "rounds": len(tailored.rounds),
        "stop": tailored.stop,
        # Where each line sits, so that a change can be shown under its job
        "entries": {
            f"{s.kind}[{si}].entries[{ei}]": e.heading or s.title
            for si, s in enumerate(ir.sections)
            for ei, e in enumerate(s.entries)
            if s.kind != "header"
        },
    }
