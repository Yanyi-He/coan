"""Stage 6: the chair turns the panel into one revision plan. It does not score.

The plan is checked in code: targets must exist, finding ids must be real, skill questions may only be
asked about requirements in the gap or partial buckets, and number questions only about real bullets.
"""

from __future__ import annotations

from ..harness import RunContext, SharedContext, StageFailed
from ..structured import StructuredOutputError
from . import prompts
from .schemas import FitVerdict, GapAnalysis, JDAnalysis, PanelResult, ResumeIR, RevisionPlan

MAX_WRITING = 12


def panel_digest(jd: JDAnalysis, fit: FitVerdict, panel: PanelResult) -> dict:
    return {
        "job": jd.title,
        "fit": fit.verdict,
        "findings": [
            {
                "id": f.id,
                "role": r.role,
                "severity": f.severity,
                "target": f.target,
                "issue": f.issue,
                "suggestion": f.suggestion,
            }
            for r in panel.reviews
            for f in r.findings
        ],
        "ats_missing_keywords": panel.ats.missing_keywords,
        "writing": [
            {"target": w.path, "rule": w.rule, "level": w.level}
            for w in sorted(panel.writing.findings, key=lambda w: w.level != "hard")[:MAX_WRITING]
        ],
    }


def open_gaps(jd: JDAnalysis, gap: GapAnalysis) -> list[dict]:
    reqs = {r.id: r for r in jd.requirements}
    return [
        {
            "requirement_id": i.requirement_id,
            "bucket": i.bucket,
            "text": reqs[i.requirement_id].text,
            "keywords": reqs[i.requirement_id].keywords,
        }
        for i in gap.items
        if i.bucket != "has" and i.requirement_id in reqs
    ]


def check_plan(plan: RevisionPlan, ir: ResumeIR, panel: PanelResult, gaps: list[dict]) -> tuple[RevisionPlan, int]:
    """Drop or repair anything that points at something that does not exist. Returns the plan and how many fixes."""
    bullets = {p for p, _ in ir.bullets()}
    places = bullets | {s.kind for s in ir.sections} | {s.title for s in ir.sections if s.title} | {"document"}
    finding_ids = {f.id for r in panel.reviews for f in r.findings}
    open_ids = {g["requirement_id"] for g in gaps}
    fixes = 0

    items = []
    for item in sorted(plan.items, key=lambda i: i.priority):
        update = {}
        if item.target not in places:
            update["target"] = "document"
        known = [f for f in item.finding_ids if f in finding_ids]
        if known != item.finding_ids:
            update["finding_ids"] = known
        fixes += bool(update)
        items.append(item.model_copy(update=update) if update else item)

    attest = [a for a in plan.attest_requests if a.requirement_id in open_ids]
    metrics = [m for m in plan.metric_requests if m.target in bullets]
    fixes += len(plan.attest_requests) - len(attest) + len(plan.metric_requests) - len(metrics)
    return plan.model_copy(update={"items": items, "attest_requests": attest, "metric_requests": metrics}), fixes


def chair(
    ctx: RunContext,
    shared: SharedContext,
    ir: ResumeIR,
    jd: JDAnalysis,
    gap: GapAnalysis,
    fit: FitVerdict,
    panel: PanelResult,
) -> RevisionPlan:
    gaps = open_gaps(jd, gap)
    try:
        plan = ctx.call_json(
            RevisionPlan,
            shared.system,
            prompts.chair_task(),
            data=prompts.chair_input(panel_digest(jd, fit, panel), gaps),
            context=shared,
            profile="strong",
            agent="chair",
            max_tokens=3000,
            temperature=0,
        )
    except StructuredOutputError as exc:
        raise StageFailed("model_output_invalid", "The chair did not produce a valid plan.") from exc
    plan, fixes = check_plan(plan, ir, panel, gaps)
    if fixes:
        ctx.emit("guardrail", {"rule": "plan_references", "action": "repaired", "count": fixes})
    return plan
