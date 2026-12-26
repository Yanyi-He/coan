"""Stages 8–10: rewrite, gates and final read, looped (docs/AGENT-PLATFORM.md §7.3).

One round: propose changes → gates → one retry for what is worth fixing → two independent final readers. What
the gates turned down and what the readers noted go back into the next round, at most `rewrite_loops` times
(default 2). The loop stops as soon as both readers would advance the résumé, there is nothing to act on, or a
round does not score better than the best one so far. The best round is offered, not the last.

Every round is saved as its own artifact, so a worker that takes over an interrupted run continues with the
next round instead of paying for the finished ones again.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from ..harness import RunContext, SharedContext, StageFailed
from ..structured import StructuredOutputError
from . import prompts
from .gates import (
    MAX_CONFIRMED_BULLETS,
    check_document,
    clean_line,
    entailment,
    over_placed,
    protected,
    rule_flags,
    with_keywords,
    writing_faults,
)
from .rules.truth import Sources
from .schemas import (
    Audit,
    AuditReply,
    Change,
    DraftChange,
    DroppedChange,
    FlagKind,
    GateReport,
    JDAnalysis,
    MetricRequest,
    ResumeIR,
    RevisionPlan,
    RewriteReply,
    Round,
    RoundSummary,
    Selection,
    StopReason,
    Tailored,
    TruthFlag,
)

DEFAULT_LOOPS = 2
HIGH_PRIORITY = 2  # plan items up to this priority get a second try when their rewrite is turned down
READERS = ("hr", "hm")
VERDICT = {"advance": 1.0, "maybe": 0.5, "reject": 0.0}
WEIGHTS = {"readers": 0.5, "ats": 0.3, "writing": 0.2}
MAX_JD_CHARS = 12_000


@dataclass
class _Batch:
    """The outcome of running one set of proposals through the per-line gates."""

    passed: list[Change] = field(default_factory=list)
    failed: list[tuple[Change, FlagKind, str]] = field(default_factory=list)


@dataclass
class Loop:
    ctx: RunContext
    ir: ResumeIR
    jd: JDAnalysis
    plan: RevisionPlan
    selection: Selection
    sources: Sources
    shared: SharedContext  # the panel's opening turns: job, requirements, résumé

    def __post_init__(self) -> None:
        self.hidden = set(self.selection.with_decision("hide"))
        self.condense = set(self.selection.with_decision("condense"))
        # Lines the panel asked about, lines to shorten and lines the member gave a number for
        self.in_plan = {i.target for i in self.plan.items} | self.condense | {f.target for f in self.sources.facts}
        self.priority: dict[str, int] = {}
        for item in self.plan.items:
            self.priority[item.id] = item.priority

    # -- proposing --------------------------------------------------------------------------------
    def editable(self) -> list[str]:
        paths = [p for p, _ in self.ir.bullets() if p not in self.hidden and protected(p, self.ir) is None]
        if self.ctx.inputs.get("rewrite_scope") == "plan":
            # Lines that show part of a requirement stay open: a confirmed skill may need one to go into
            open_ = self.in_plan | set(self.sources.same_meaning)
            return [p for p in paths if p in open_ or p.startswith(("skills", "summary"))]
        return paths

    def propose(self, feedback: list[dict]) -> list[DraftChange]:
        only = {f["target"] for f in feedback} if feedback else None
        paths = self.editable()
        if only is not None and "document" not in only:
            paths = [p for p in paths if p in only]
        if not paths:
            return []
        rows = [{"id": p, "decision": "condense" if p in self.condense else "keep"} for p in paths]
        try:
            reply = self.ctx.call_json(
                RewriteReply,
                self.shared.system,
                prompts.rewrite_task(self.ctx.lang, feedback=bool(feedback), bullets=MAX_CONFIRMED_BULLETS),
                data=prompts.rewrite_input(rows, self.plan.items, self.sources.facts, feedback),
                context=self.shared,
                profile="strong",
                agent="rewriter",
                max_tokens=6000,
                temperature=0.3 if feedback else 0,
            )
        except StructuredOutputError as exc:
            if feedback:  # the previous round stands
                self.ctx.emit("guardrail", {"rule": "rewrite_reply", "action": "round_skipped"})
                return []
            raise StageFailed("model_output_invalid", "The rewriter did not return valid changes.") from exc
        # The model can see the entire résumé. Only the requested lines are open in this round.
        return [d for d in reply.changes if d.path in paths or protected(d.path, self.ir)]

    def retry(self, failed: list[tuple[Change, FlagKind, str]]) -> list[DraftChange]:
        rows = [
            {
                "path": c.path,
                "original": c.original,
                "your_rewrite": c.revised,
                "fault": kind,
                "detail": detail,
                "support": c.support,
            }
            for c, kind, detail in failed
        ]
        try:
            reply = self.ctx.call_json(
                RewriteReply,
                self.shared.system,
                prompts.retry_task(self.ctx.lang),
                data=prompts.retry_input(rows, self.sources.facts),
                context=self.shared,
                profile="strong",
                agent="rewriter.retry",
                max_tokens=3000,
                temperature=0,
            )
        except StructuredOutputError:
            return []
        wanted = {c.path for c, _, _ in failed}
        return [d for d in reply.changes if d.path in wanted]

    # -- gating ---------------------------------------------------------------------------------
    def to_change(self, draft: DraftChange, id: str) -> Change:
        change = Change(
            id=id,
            path=draft.path,
            original=self.sources.bullets.get(draft.path, ""),
            revised=clean_line(draft.revised),
            reason=draft.reason.strip()[:300],
            plan_item_ids=[i for i in draft.plan_item_ids if i in self.priority],
            support=[s for s in draft.support if s in self.sources.bullets or s in self.sources.by_id],
        )
        return with_keywords(change, self.sources)

    def gate(self, changes: list[Change]) -> _Batch:
        batch = _Batch()
        plausible = []
        for c in changes:
            reason = protected(c.path, self.ir)
            if reason:
                batch.failed.append((c, "protected", reason))
                continue
            flags = rule_flags(c, self.sources, condensed=c.path in self.condense)
            if flags:
                batch.failed.append((c, flags[0].kind, ", ".join(f.detail for f in flags)[:300]))
            else:
                plausible.append(c)
        too_far = entailment(self.ctx, plausible, self.sources)
        for c in plausible:
            if c.id in too_far:
                batch.failed.append((c, "unsupported_claim", too_far[c.id][:300]))
            elif faults := writing_faults(c, self.ir):
                batch.failed.append((c, "writing", ", ".join(faults)))
            else:
                batch.passed.append(c)
        return batch

    def worth_retrying(self, change: Change, kind: FlagKind) -> bool:
        if kind == "protected":
            return False
        return (
            kind == "writing"
            or change.path in self.condense
            or any(self.priority[i] <= HIGH_PRIORITY for i in change.plan_item_ids)
        )

    # -- one round ---------------------------------------------------------------------------------
    def run(self, number: int, previous: list[Round]) -> Round:
        ctx = self.ctx
        feedback = feedback_of(previous[-1], self.hidden) if previous else []
        drafts = self.propose(feedback)
        # The model may only point at a line once; the last word on a line wins
        latest = {d.path: d for d in drafts}
        proposed = [self.to_change(d, f"c{number}.{i + 1}") for i, d in enumerate(latest.values())]
        proposed = [c for c in proposed if c.revised and c.revised != c.original]
        first = self.gate(proposed)
        flags = [TruthFlag(change_id=c.id, path=c.path, kind=k, detail=d) for c, k, d in first.failed]
        again = [(c, k, d) for c, k, d in first.failed if self.worth_retrying(c, k)]
        dropped = [_dropped(c, k, d) for c, k, d in first.failed]
        accepted = list(first.passed)
        if again:
            redone = [self.to_change(d, f"c{number}.r{i + 1}") for i, d in enumerate(self.retry(again))]
            second = self.gate([c for c in redone if c.revised and c.revised != c.original])
            accepted += second.passed
            fixed = {c.path for c in second.passed}
            dropped = [d for d in dropped if d.path not in fixed]
            flags = [f.model_copy(update={"action": "regenerated"}) if f.path in fixed else f for f in flags]
            flags += [TruthFlag(change_id=c.id, path=c.path, kind=k, detail=d) for c, k, d in second.failed]

        merged = {c.path: c for c in (previous[-1].changes if previous else [])}
        merged |= {c.path: c for c in accepted}
        order = {p: i for i, (p, _) in enumerate(self.ir.bullets())}
        changes = sorted(merged.values(), key=lambda c: order[c.path])
        if not previous:
            changes = [*changes, *self.skills_changes({c.path for c in changes})]
        for change_id, detail in over_placed(changes).items():
            c = next(c for c in changes if c.id == change_id)
            changes.remove(c)
            dropped.append(_dropped(c, "placement", detail))
            flags.append(TruthFlag(change_id=c.id, path=c.path, kind="placement", detail=detail))

        texts = {c.path: c.revised for c in changes}
        doc = check_document(self.ir, self.jd, texts, self.hidden, self.sources)
        gates = GateReport(
            flags=flags,
            checked=len(proposed),
            first_pass=len(first.passed),
            writing=doc.writing,
            ats_before=doc.ats_before,
            ats_after=doc.ats_after,
            ats_drops=doc.ats_drops,
            title_changes=doc.title_changes,
            passed=doc.passed,
        )
        audits = self.read(number, texts)
        score = round(
            WEIGHTS["readers"] * sum(VERDICT[a.verdict] for a in audits) / len(audits)
            + WEIGHTS["ats"] * doc.ats_after.overall
            + WEIGHTS["writing"] * doc.writing.score,
            4,
        )
        result = Round(number=number, changes=changes, dropped=dropped, gates=gates, audits=audits, score=score)
        ctx.emit(
            "round.completed",
            {
                "round": number,
                "proposed": len(proposed),
                "accepted": len(accepted),
                "dropped": len(dropped),
                "verdicts": {a.role: a.verdict for a in audits},
                "score": score,
            },
        )
        return result

    def skills_changes(self, taken: set[str]) -> list[Change]:
        """Confirmed skills go into the skills list by code: always, once, and with everything else kept."""
        missing = [f for f in self.sources.confirmed()]
        if not missing:
            return []
        lists = [p for p in self.editable() if p.startswith("skills") and p not in taken]
        if not lists:
            return []
        path = lists[-1]
        original = self.sources.bullets[path]
        capitals = sum(w.strip()[:1].isupper() for w in original.split(",")) * 2 > len(original.split(","))
        words = [f.keyword.strip() for f in missing]
        words = list(dict.fromkeys(w[:1].upper() + w[1:] if capitals else w for w in words))
        separator = "、" if "、" in original and "," not in original else ", "
        return [
            Change(
                id="c.skills",
                path=path,
                original=original,
                revised=original.rstrip(" .;,，、。") + separator + separator.join(words),
                support=[f.id for f in missing],
                keywords=words,
                source="code",
            )
        ]

    # -- the final readers -------------------------------------------------------------------------
    def read(self, number: int, texts: dict[str, str]) -> list[Audit]:
        """Two readers in separate calls. They get the posting and the tailored résumé, never the plan, the
        reasons, the original lines or each other's answer."""
        ctx = self.ctx
        system = prompts.audit_system(ctx.lang)
        content = prompts.audit_context(self.ir, texts, self.hidden, self.jd, str(ctx.inputs["jd_text"])[:MAX_JD_CHARS])
        known = {p for p, _ in self.ir.bullets()} - self.hidden

        def one(role: str) -> Audit | None:
            try:
                reply = ctx.call_json(
                    AuditReply,
                    system,
                    prompts.audit_task(role, self.jd),
                    data=content,
                    profile="strong",
                    agent=f"audit.{role}",
                    max_tokens=1500,
                    temperature=0,
                )
            except StructuredOutputError:
                ctx.emit("guardrail", {"rule": "invalid_audit", "action": "dropped", "role": role})
                return None
            return Audit(
                role=role,  # type: ignore[arg-type]
                **reply.model_dump(exclude={"strongest", "weakest", "notes"}),
                strongest=[p for p in reply.strongest if p in known],
                weakest=[p for p in reply.weakest if p in known],
                notes=[n for n in reply.notes if n.target in known or n.target == "document"],
            )

        with ThreadPoolExecutor(max_workers=len(READERS)) as pool:
            replies = [f.result() for f in [pool.submit(ctx.in_thread, one, role) for role in READERS]]
        audits = [a for a in replies if a is not None]
        if not audits:
            raise StageFailed("audit_failed", "The final read did not return a valid answer.")
        return audits


def _dropped(change: Change, kind: FlagKind, detail: str) -> DroppedChange:
    return DroppedChange(path=change.path, original=change.original, revised=change.revised, kind=kind, detail=detail)


def feedback_of(last: Round, hidden: set[str]) -> list[dict]:
    """What the next round has to act on. The final readers' notes and the gates' findings, by line."""
    rows = [
        {"target": n.target, "from": "final reader", "issue": n.issue}
        for a in last.audits
        if a.verdict != "advance"
        for n in a.notes
        if n.target not in hidden
    ]
    rows += [
        {"target": d.path, "from": "checks", "issue": f"{d.kind}: {d.detail}", "turned_down": d.revised}
        for d in last.dropped
        if d.kind not in ("protected", "placement")
    ]
    rows += [
        {"target": "document", "from": "checks", "issue": f"the hiring-system score fell: {part}"}
        for part in last.gates.ats_drops
    ]
    return rows


def stop_reason(rounds: list[Round], loops: int, hidden: set[str]) -> StopReason | None:
    last = rounds[-1]
    if last.gates.passed and all(a.verdict == "advance" for a in last.audits):
        return "passed"
    if len(rounds) > 1 and last.score <= max(r.score for r in rounds[:-1]):
        return "no_gain"
    if len(rounds) > loops:
        return "max_rounds"
    if not feedback_of(last, hidden):
        return "no_feedback"
    return None


QUESTIONS = {
    "en": {
        "new_number": "What number belongs here? The rewrite used “{detail}”, which your résumé doesn't state.",
        "new_skill": "Did you use {detail} in this work? The rewrite mentioned it, but your résumé doesn't.",
        "other": "The rewrite said “{detail}”. If that is right, add it in your own words.",
    },
    "zh": {
        "new_number": "这里应该是什么数字？改写用了「{detail}」，但你的简历里没有写。",
        "new_skill": "这项工作用到了 {detail} 吗？改写提到了它，但你的简历里没有。",
        "other": "改写里写了「{detail}」。如果属实，可以用你自己的话补上。",
    },
}


def open_questions(best: Round, plan: RevisionPlan, lang: str) -> list[MetricRequest]:
    """A rewrite that carried out an important plan item and was turned down becomes a question to the member."""
    important = {i.target for i in plan.items if i.priority <= HIGH_PRIORITY}
    words = QUESTIONS["zh" if lang == "zh" else "en"]
    out: list[MetricRequest] = []
    for d in best.dropped:
        if (
            d.path in important
            and d.kind in ("new_number", "new_skill", "new_entity", "unsupported_claim")
            and d.detail
        ):
            template = words.get(d.kind, words["other"])
            detail = d.detail if d.detail != "not_checked" else d.revised
            out.append(MetricRequest(id=f"q{len(out) + 1}", target=d.path, question=template.format(detail=detail)))
    return out[:6]


def tailor(loop: Loop) -> Tailored:
    ctx = loop.ctx
    loops = int(ctx.inputs.get("rewrite_loops", DEFAULT_LOOPS))
    saved = ctx.store.load_artifacts()
    rounds: list[Round] = []
    stop: StopReason | None = None
    while stop is None:
        number = len(rounds) + 1
        name = f"round_{number}"
        if name in saved:
            result = Round.model_validate(saved[name])
        else:
            ctx.budget.check()
            result = loop.run(number, rounds)
            ctx.store.save_artifact(name, result.model_dump(mode="json"))
        rounds.append(result)
        stop = stop_reason(rounds, loops, loop.hidden)
    best = max(rounds, key=lambda r: (r.score, -r.number))
    placed = {k.lower() for c in best.changes for k in c.keywords}
    return Tailored(
        changes=best.changes,
        dropped=best.dropped,
        gates=best.gates,
        audits=best.audits,
        rounds=[
            RoundSummary(
                number=r.number,
                score=r.score,
                proposed=r.gates.checked,
                accepted=len(r.changes),
                dropped=len(r.dropped),
                verdicts={a.role: a.verdict for a in r.audits},
            )
            for r in rounds
        ],
        stop=stop,
        unplaced_keywords=[f.keyword for f in loop.sources.confirmed() if f.keyword.lower() not in placed],
        questions=open_questions(best, loop.plan, ctx.lang),
    )
