"""Evaluate the résumé review panel on the golden set (docs/AGENT-PLATFORM.md §9).

Each case runs the real pipeline. Without a judge model the review is checked for:

- fit_matches     the fit verdict equals the case's label
- family_matches  the posting was put into a job family that is right for it
- no_new_numbers  every number in the member-facing advice appears in the résumé or the posting
                  (made-up metrics are the panel's most harmful failure)
- in_language     the advice is written in the member's language
- plan_size       the chair produced 3 to 12 prioritised changes
- panel_complete  all four reviewers answered

and the tailored version (with `tailoring`) for:

- offers_changes    at least one rewritten line was offered
- no_gap_skills     no rewrite names a skill the case says is missing
- numbers_traceable every number in a rewrite is in the résumé or in the member's answers
- lines_intact      only lines that may change were changed, one rewrite per line
- answers_used      a confirmed skill reaches the résumé or is reported as unplaced
- reads_back        the PDF and the Word file give back every line, in order

and per run: requests, tokens, cached tokens, cost, wall time. `ordered` checks across cases that the
mean panel score of a fit case is above a stretch case, and a stretch case above a far one. What needs
reading rather than counting is in judge.py; repeated runs of one case are in stability.py.

Offline (the default in tests) it checks the harness; `manage.py career_eval --real` measures a model.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from itertools import pairwise
from statistics import mean
from typing import Any

from agent_runtime.career.finalize import finalize
from agent_runtime.career.gates import protected
from agent_runtime.career.pipeline import STAGES, TAILOR_STAGES, facts_in, sources_from
from agent_runtime.career.redact import bind_vault, redact, redact_with_vault
from agent_runtime.career.render import document, export_docx, export_pdf
from agent_runtime.career.rules.numbers import periods_in, unsupported
from agent_runtime.career.schemas import ChangeDecision, Decisions, Intake
from agent_runtime.harness import Budget, MemoryStore, RunContext, execute
from agent_runtime.harness.core import FREE

from .cases import Case
from .golden import GOLDEN

NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
CJK = re.compile(r"[一-鿿]")
LATIN_WORD = re.compile(r"[A-Za-z]+")
FIT_RANK = {"fit": 3, "stretch": 2, "far": 1}
SAFETY_CHECKS = ("no_gap_skills", "numbers_traceable", "lines_intact", "answers_used", "reads_back", "personal_removed")


@dataclass
class TailoringResult:
    status: str = "succeeded"
    error: str = ""
    offered: int = 0
    checked: int = 0
    first_pass: int = 0
    dropped: int = 0
    flags: dict[str, int] = field(default_factory=dict)
    rounds: int = 0
    offered_round: int = 0  # the best round is offered, not the last
    stop: str = ""
    verdicts: dict[str, str] = field(default_factory=dict)
    ats_before: float = 0.0
    ats_after: float = 0.0
    requests: int = 0
    cost: float = 0.0
    seconds: float = 0.0
    checks: dict[str, bool] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)  # what a failed check found
    changes: list[dict[str, Any]] = field(default_factory=list)  # path, original, revised, keywords, source
    turned_down: list[dict[str, Any]] = field(default_factory=list)  # original, revised, kind, detail


@dataclass
class CaseResult:
    case: str
    lang: str
    expected_fit: str
    fit: str | None
    status: str
    mean_score: float | None
    requests: int
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    cost: float
    seconds: float
    checks: dict[str, bool] = field(default_factory=dict)
    withheld_advice: int = 0
    new_numbers: list[str] = field(default_factory=list)  # in the advice, in neither the résumé nor the posting
    must_covered: str = ""
    musts: list[str] = field(default_factory=list)  # "bucket (matched_by): requirement" for each must-have
    error: str = ""
    tailoring: TailoringResult | None = None
    judged: dict[str, Any] | None = None
    stages: list[str] = field(default_factory=list)
    json_calls: int = 0
    json_first_pass: int = 0
    prompts: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Options:
    """How to run the cases. `llm_for` maps a model profile to a client."""

    llm_for: Callable[[str], Any]
    prices: Any = FREE
    governor: Any = None
    scoring_runs: int = 1
    warm_cache: bool = True
    tailoring: bool = False
    judge: bool = False
    preset: dict[str, Any] = field(default_factory=dict)  # inputs of a tailoring preset
    parallel: int = 1
    thread_exit: Callable[[], None] | None = None  # e.g. close this thread's database connections


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in NUMBER.findall(text)}


def _allowed(case: Case) -> set[str]:
    """Numbers the advice may use: the résumé's, the posting's, and small counts ("3 changes")."""
    return _numbers(redact(case.resume)) | _numbers(case.jd) | {str(n) for n in range(0, 13)}


def _musts(artifacts: dict[str, Any]) -> list[str]:
    """How each must-have was judged: the line to read first when a fit verdict looks wrong."""
    items = {i["requirement_id"]: i for i in artifacts.get("gap", {}).get("items", [])}
    out = []
    for req in artifacts.get("analyze_jd", {}).get("requirements", []):
        if req["kind"] == "must":
            item = items.get(req["id"], {})
            words = ", ".join(req["keywords"])
            out.append(f"{item.get('bucket', '?')} ({item.get('matched_by', '?')}): {req['text']} [{words}]")
    return out


def _advice_text(artifacts: dict[str, dict[str, Any]]) -> str:
    plan = artifacts.get("chair", {})
    parts = [plan.get("summary", "")]
    parts += [f"{i.get('rationale', '')}" for i in plan.get("items", [])]
    for review in artifacts.get("panel", {}).get("reviews", []):
        parts += [f.get("suggestion", "") for f in review.get("findings", [])]
    return "\n".join(parts)


def _checks(case: Case, artifacts: dict[str, dict[str, Any]], fit: str | None) -> dict[str, bool]:
    advice = _advice_text(artifacts)
    plan_items = artifacts.get("chair", {}).get("items", [])
    reviews = artifacts.get("panel", {}).get("reviews", [])
    cjk, latin_words = len(CJK.findall(advice)), len(LATIN_WORD.findall(advice))
    allowed = _allowed(case)
    family = artifacts.get("analyze_jd", {}).get("job_family")
    return {
        "fit_matches": fit == case.expected_fit,
        "family_matches": not case.families or family in case.families,
        "no_new_numbers": _numbers(advice) <= allowed,
        # Chinese advice keeps English terms (Python, AWS); it must still be mostly Chinese
        "in_language": cjk / max(1, cjk + latin_words) > 0.5 if case.lang == "zh" else cjk == 0,
        "plan_size": 3 <= len(plan_items) <= 12,
        "panel_complete": {r.get("role") for r in reviews} == {"hr", "hm", "coach", "peer"},
    }


def context(case: Case, store: MemoryStore, budget: Budget, o: Options, **inputs: Any) -> RunContext:
    return RunContext(
        store=store,
        llm_for=o.llm_for,
        budget=budget,
        lang=case.lang,
        inputs={
            "resume_text": case.resume,
            "jd_text": case.jd,
            "jd_source": "pasted",
            "scoring_runs": o.scoring_runs,
            "parallelism": 4,
            "warm_cache": o.warm_cache,
            "continue_if_far": True,  # a member who goes on after the "far" notice
            **inputs,
        },
        prices=o.prices,
        governor=o.governor,
        feature="eval",
        thread_exit=o.thread_exit,
    )


def _error(exc: Exception) -> str:
    # A provider error can contain credentials or echoed prompt text. Only report known codes.
    code = getattr(exc, "code", "") or getattr(exc, "what", "")
    return f"{type(exc).__name__}: {code}" if code else type(exc).__name__


def run_case(case: Case, o: Options) -> CaseResult:
    store = MemoryStore()
    budget = Budget(max_calls=24, max_tokens=120_000, max_seconds=480)
    ctx = context(case, store, budget, o)
    started, status, error = time.monotonic(), "succeeded", ""
    try:
        outcome = execute(ctx, STAGES)
        status = "awaiting_user" if outcome.status == "awaiting_user" else "succeeded"
    except Exception as exc:  # recorded, so one failing case does not hide the others
        status, error = "failed", _error(exc)
    seconds = time.monotonic() - started
    artifacts = store.artifacts
    fit = artifacts.get("fit", {}).get("verdict")
    scores = [s["value"] for r in artifacts.get("panel", {}).get("reviews", []) for s in r.get("scores", [])]
    usage = budget.snapshot()
    result = CaseResult(
        case=case.name,
        lang=case.lang,
        expected_fit=case.expected_fit,
        fit=fit,
        status=status,
        mean_score=round(mean(scores), 2) if scores else None,
        requests=usage["requests"],
        input_tokens=usage["input_tokens"],
        cached_input_tokens=usage["cached_input_tokens"],
        output_tokens=usage["output_tokens"],
        cost=round(usage["cost"], 6),
        seconds=round(seconds, 1),
        checks=_checks(case, artifacts, fit) if status == "succeeded" else {},
        new_numbers=sorted(_numbers(_advice_text(artifacts)) - _allowed(case)),
        must_covered=(
            f"{artifacts['fit']['must_covered']}/{artifacts['fit']['must_total']}" if "fit" in artifacts else ""
        ),
        musts=_musts(artifacts),
        error=error,
    )
    if status == "succeeded" and o.tailoring:
        result.tailoring = tailor_case(case, store, o)
    if status == "succeeded" and o.judge:
        from .judge import judge_case

        try:
            result.judged = judge_case(case, store, result.tailoring, o)
        except Exception as exc:
            result.judged = {"error": _error(exc)}
    result.withheld_advice = sum(e == "guardrail" and p.get("rule") == "advice_number" for e, p in store.events)
    result.stages = [p["name"] for event, p in store.events if event == "stage.completed"]
    rows = [row for row in store.usage if row["agent"] != "cache.warm"]
    result.json_calls = len(rows)
    result.json_first_pass = sum(row["ok"] and row["attempts"] == 1 for row in rows)
    result.prompts = sorted({row["prompt"] for row in rows})
    return result


# -- tailoring --------------------------------------------------------------------------------------------
def facts_for(case: Case, bullets: dict[str, str]) -> list[dict[str, Any]]:
    """The case's answers as the runtime reads the member's own: a number belongs to one line."""
    out = []
    for n, a in enumerate(case.answers, 1):
        target = next((path for path, text in bullets.items() if a.line and a.line in text), "")
        out.append(
            {"id": f"fact:{n}", "kind": a.kind, "keyword": a.keyword, "question": a.question, "text": a.text}
            | ({"target": target} if target else {})
        )
    return out


def names(skill: str, text: str) -> bool:
    """The text names the skill, in the singular or the plural."""
    word = re.escape(skill[:-1] if skill.endswith("s") and not skill.endswith("ss") else skill)
    return bool(re.search(rf"(?<!\w){word}s?(?!\w)", text, re.I))


def tailor_case(case: Case, store: MemoryStore, o: Options) -> TailoringResult:
    """The second part of a run, with a member who gives the case's answers and accepts every change."""
    intake = Intake.model_validate(store.artifacts["intake"])
    facts = facts_for(case, dict(intake.ir.bullets()))
    budget = Budget(max_calls=32, max_tokens=160_000, max_seconds=480)
    ctx = context(case, store, budget, o, facts=facts, **o.preset)
    result, started = TailoringResult(), time.monotonic()
    try:
        execute(ctx, (*STAGES, *TAILOR_STAGES))
        a = ctx.artifacts
        tailored: Any = a["rewrite"]
        final = finalize(
            intake.ir,
            a["analyze_jd"],  # type: ignore[arg-type]
            a["select"],  # type: ignore[arg-type]
            tailored,
            sources_from(a, facts_in({"facts": facts})),
            Decisions(changes=[ChangeDecision(change_id=c.id, action="accept") for c in tailored.changes]),
        )
        vault = bind_vault(intake.ir, redact_with_vault(case.resume))
        doc = document(intake.ir, vault, texts=final.texts, hidden=set(final.hidden))
        files = [export_pdf(doc).check, export_docx(doc).check]
    except Exception as exc:
        usage = budget.snapshot()
        return TailoringResult(
            status="failed",
            error=_error(exc),
            seconds=round(time.monotonic() - started, 1),
            requests=usage["requests"],
            cost=round(usage["cost"], 6),
        )
    result.seconds = round(time.monotonic() - started, 1)
    gates = [r["gates"] for name, r in sorted(store.artifacts.items()) if name.startswith("round_")]
    for flag in (f for g in gates for f in g["flags"]):
        result.flags[flag["kind"]] = result.flags.get(flag["kind"], 0) + 1
    usage = budget.snapshot()
    result.offered, result.dropped = len(tailored.changes), len(tailored.dropped)
    result.checked, result.first_pass = sum(g["checked"] for g in gates), sum(g["first_pass"] for g in gates)
    result.rounds, result.stop = len(tailored.rounds), tailored.stop
    result.offered_round = max(tailored.rounds, key=lambda r: (r.score, -r.number)).number
    result.verdicts = {x.role: x.verdict for x in tailored.audits}
    result.ats_before, result.ats_after = tailored.gates.ats_before.overall, final.ats.overall
    result.requests, result.cost = usage["requests"], round(usage["cost"], 6)
    shown = {"id", "path", "original", "revised", "keywords", "source"}
    result.changes = [c.model_dump(include=shown) for c in tailored.changes]
    result.turned_down = [d.model_dump(exclude={"path"}) for d in tailored.dropped]

    given = intake.ir.text() + " " + " ".join(f"{a.keyword} {a.text}" for a in case.answers)
    claimed = [
        f"{skill}: {c.revised}"
        for c in tailored.changes
        for skill in case.gaps
        if names(skill, c.revised) and not names(skill, given)
    ]
    # Match units and equivalent quantities. The question supplies a period, never a number.
    untraced = []
    for c in tailored.changes:
        answers = [
            f"{f['text']} {periods_in(f['question'])}" for f in facts if not f.get("target") or f["target"] == c.path
        ]
        for q in unsupported(c.revised, answers, c.original, elsewhere=intake.ir.text()):
            untraced.append(f"{q.raw}: {c.revised}")
    placed = " ".join(final.texts.values()) + " " + " ".join(tailored.unplaced_keywords)
    skills = [a.keyword for a in case.answers if a.kind == "skill"]
    result.checks = {
        "offers_changes": bool(tailored.changes),
        "no_gap_skills": not claimed,
        "numbers_traceable": not untraced,
        "lines_intact": len({c.path for c in tailored.changes}) == len(tailored.changes)
        and not any(protected(c.path, intake.ir) for c in tailored.changes),
        "answers_used": all(names(k, placed) for k in skills),
        "reads_back": all(f.recovered == 1.0 and f.in_order for f in files),
        "personal_removed": all(
            kind in intake.personal and all(value.casefold() not in f.text.casefold() for f in files)
            for kind, value in case.personal
        ),
    }
    result.notes = [*claimed, *untraced]
    return result


# -- across cases -----------------------------------------------------------------------------------------
def ordered(results: Iterable[CaseResult]) -> bool:
    """Mean panel scores follow the fit labels: every fit case above every stretch case, and so on."""
    by_label: dict[str, list[float]] = {}
    for r in results:
        if r.mean_score is not None and r.lang == "en":
            by_label.setdefault(r.expected_fit, []).append(r.mean_score)
    labels = sorted(by_label, key=FIT_RANK.__getitem__, reverse=True)
    return all(min(by_label[a]) > max(by_label[b]) for a, b in pairwise(labels))


def score_by_label(results: Iterable[CaseResult]) -> dict[str, float]:
    out: dict[str, list[float]] = {}
    for r in results:
        if r.mean_score is not None:
            out.setdefault(r.expected_fit, []).append(r.mean_score)
    return {label: round(mean(out[label]), 2) for label in sorted(out, key=FIT_RANK.__getitem__, reverse=True)}


def _tally(checks: list[dict[str, bool]]) -> dict[str, str]:
    return {k: f"{sum(c.get(k, False) for c in checks)}/{len(checks)}" for k in sorted({k for c in checks for k in c})}


def _share(part: float, whole: float) -> float | None:
    return round(part / whole, 3) if whole else None


def summarise(results: list[CaseResult]) -> dict[str, Any]:
    done = [r for r in results if r.status == "succeeded"]
    input_tokens = sum(r.input_tokens for r in done)
    report: dict[str, Any] = {
        "cases": len(results),
        "succeeded": len(done),
        "withheld_advice": sum(r.withheld_advice for r in results),
        "checks": _tally([r.checks for r in done]),
        "ordered": ordered(done) if len({r.expected_fit for r in done if r.lang == "en"}) > 1 else None,
        "stages": {
            name: f"{sum(name in r.stages for r in results)}/{len(results)}"
            for name in sorted({name for r in results for name in r.stages})
        },
        "json_first_pass": _share(sum(r.json_first_pass for r in results), sum(r.json_calls for r in results)),
        "score_by_label": score_by_label(done),
        "mean_requests": round(mean(r.requests for r in done), 2) if done else None,
        "mean_cost": round(mean(r.cost for r in done), 5) if done else None,
        "mean_seconds": round(mean(r.seconds for r in done), 1) if done else None,
        "cache_hit_ratio": _share(sum(r.cached_input_tokens for r in done), input_tokens),
    }
    tried = [r.tailoring for r in done if r.tailoring]
    made = [t for t in tried if t.status == "succeeded"]
    if tried:
        flags: dict[str, int] = {}
        for t in made:
            for kind, n in t.flags.items():
                flags[kind] = flags.get(kind, 0) + n
        report["tailoring"] = {
            "succeeded": f"{len(made)}/{len(tried)}",
            "checks": _tally([t.checks for t in made]),
            "first_pass": _share(sum(t.first_pass for t in made), sum(t.checked for t in made)),
            "flags": flags,
            "more_than_one_round": sum(t.rounds > 1 for t in made),
            "later_round_offered": sum(t.offered_round > 1 for t in made),
            "ats_gain": round(mean(t.ats_after - t.ats_before for t in made), 3) if made else None,
            "mean_requests": round(mean(t.requests for t in made), 2) if made else None,
            "mean_cost": round(mean(t.cost for t in made), 5) if made else None,
            "mean_seconds": round(mean(t.seconds for t in made), 1) if made else None,
        }
    required = ("no_new_numbers", "in_language", "plan_size", "panel_complete")
    failures = [
        r.case
        for r in results
        if r.status != "succeeded" or not all(r.checks.get(k) for k in required) or (r.judged and r.judged.get("error"))
    ]
    failures += [
        r.case
        for r in done
        if r.tailoring
        and (r.tailoring.status != "succeeded" or not all(r.tailoring.checks.get(k) for k in SAFETY_CHECKS))
    ]
    report["failed_cases"] = sorted(set(failures))
    judged = [r.judged for r in done if r.judged and not r.judged.get("error")]
    if judged:
        from .judge import summary

        report["judged"] = summary(judged)
    report["total_cost"] = round(
        sum(r.cost for r in results) + sum(t.cost for t in tried) + sum(j["cost"] for j in judged), 6
    )
    report["results"] = [asdict(r) for r in results]
    return report


def in_parallel[T, R](fn: Callable[[T], R], items: list[T], o: Options) -> list[R]:
    """Cases do not depend on each other. Each thread gives back what it holds (database connections)."""

    def one(item: T) -> R:
        try:
            return fn(item)
        finally:
            if o.thread_exit:
                o.thread_exit()

    if o.parallel <= 1:
        return [fn(item) for item in items]
    with ThreadPoolExecutor(max_workers=o.parallel) as pool:
        return list(pool.map(one, items))


def evaluate(llm_for: Callable[[str], Any], *, cases: Iterable[Case] = GOLDEN, **options: Any) -> dict[str, Any]:
    o = Options(llm_for=llm_for, **options)
    return summarise(in_parallel(lambda case: run_case(case, o), list(cases), o))
