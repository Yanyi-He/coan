"""Evaluate the résumé review panel on the synthetic cases (docs/AGENT-PLATFORM.md §9).

Each case runs the real pipeline; what is measured needs no judge model:

- fit_matches     the fit verdict equals the case's label
- no_new_numbers  every number in the member-facing advice appears in the résumé or the posting
                  (made-up metrics are the panel's most harmful failure)
- in_language     the advice is written in the member's language
- plan_size       the chair produced 3 to 12 prioritised changes
- panel_complete  all four reviewers answered

and per run: requests, tokens, cached tokens, cost, wall time. `ordered` checks across cases that the
mean panel score of a fit case is above a stretch case, and a stretch case above a far one.

Offline (the default in tests) it checks the harness; `manage.py career_eval --real` measures a model.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from itertools import pairwise
from statistics import mean
from typing import Any

from agent_runtime.career.pipeline import STAGES
from agent_runtime.harness import Budget, MemoryStore, RunContext, execute
from agent_runtime.harness.core import FREE

from .cases import CASES, Case

NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
CJK = re.compile(r"[一-鿿]")
LATIN_WORD = re.compile(r"[A-Za-z]+")
FIT_RANK = {"fit": 3, "stretch": 2, "far": 1}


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
    new_numbers: list[str] = field(default_factory=list)  # in the advice, in neither the résumé nor the posting
    must_covered: str = ""
    musts: list[str] = field(default_factory=list)  # "bucket (matched_by): requirement" for each must-have
    error: str = ""


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in NUMBER.findall(text)}


def _allowed(case: Case) -> set[str]:
    """Numbers the advice may use: the résumé's, the posting's, and small counts ("3 changes")."""
    return _numbers(case.resume) | _numbers(case.jd) | {str(n) for n in range(0, 13)}


def _musts(artifacts: dict[str, Any]) -> list[str]:
    """How each must-have was judged: the line to read first when a fit verdict looks wrong."""
    items = {i["requirement_id"]: i for i in artifacts.get("gap", {}).get("items", [])}
    out = []
    for req in artifacts.get("analyze_jd", {}).get("requirements", []):
        if req["kind"] == "must":
            item = items.get(req["id"], {})
            out.append(f"{item.get('bucket', '?')} ({item.get('matched_by', '?')}): {req['text']}")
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
    return {
        "fit_matches": fit == case.expected_fit,
        "no_new_numbers": _numbers(advice) <= allowed,
        # Chinese advice keeps English terms (Python, AWS); it must still be mostly Chinese
        "in_language": cjk / max(1, cjk + latin_words) > 0.5 if case.lang == "zh" else cjk == 0,
        "plan_size": 3 <= len(plan_items) <= 12,
        "panel_complete": {r.get("role") for r in reviews} == {"hr", "hm", "coach", "peer"},
    }


def run_case(
    case: Case,
    *,
    llm_for: Callable[[str], Any],
    prices: Any = FREE,
    governor: Any = None,
    scoring_runs: int = 1,
    warm_cache: bool = True,
) -> CaseResult:
    store = MemoryStore()
    budget = Budget(max_calls=24, max_tokens=120_000, max_seconds=480)
    ctx = RunContext(
        store=store,
        llm_for=llm_for,
        budget=budget,
        lang=case.lang,
        inputs={
            "resume_text": case.resume,
            "jd_text": case.jd,
            "jd_source": "pasted",
            "scoring_runs": scoring_runs,
            "parallelism": 4,
            "warm_cache": warm_cache,
            "continue_if_far": True,  # a member who goes on after the "far" notice
        },
        prices=prices,
        governor=governor,
        feature="eval",
    )
    started, status, error = time.monotonic(), "succeeded", ""
    try:
        outcome = execute(ctx, STAGES)
        status = "awaiting_user" if outcome.status == "awaiting_user" else "succeeded"
    except Exception as exc:  # recorded, so one failing case does not hide the others
        status, error = "failed", f"{type(exc).__name__}: {getattr(exc, 'code', '') or exc}"[:200]
    seconds = time.monotonic() - started
    artifacts = store.artifacts
    fit = artifacts.get("fit", {}).get("verdict")
    scores = [s["value"] for r in artifacts.get("panel", {}).get("reviews", []) for s in r.get("scores", [])]
    usage = budget.snapshot()
    return CaseResult(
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


def ordered(results: Iterable[CaseResult]) -> bool:
    """Mean panel scores follow the fit labels: every fit case above every stretch case, and so on."""
    by_label: dict[str, list[float]] = {}
    for r in results:
        if r.mean_score is not None and r.lang == "en":
            by_label.setdefault(r.expected_fit, []).append(r.mean_score)
    labels = sorted(by_label, key=FIT_RANK.__getitem__, reverse=True)
    return all(min(by_label[a]) > max(by_label[b]) for a, b in pairwise(labels))


def summarise(results: list[CaseResult]) -> dict[str, Any]:
    done = [r for r in results if r.status == "succeeded"]
    checks = sorted({k for r in done for k in r.checks})
    input_tokens = sum(r.input_tokens for r in done)
    return {
        "cases": len(results),
        "succeeded": len(done),
        "checks": {k: f"{sum(r.checks.get(k, False) for r in done)}/{len(done)}" for k in checks},
        "ordered": ordered(done),
        "mean_requests": round(mean(r.requests for r in done), 2) if done else None,
        "mean_cost": round(mean(r.cost for r in done), 5) if done else None,
        "mean_seconds": round(mean(r.seconds for r in done), 1) if done else None,
        "cache_hit_ratio": round(sum(r.cached_input_tokens for r in done) / input_tokens, 3) if input_tokens else None,
        "results": [asdict(r) for r in results],
    }


def evaluate(llm_for: Callable[[str], Any], *, cases: Iterable[Case] = CASES, **options: Any) -> dict[str, Any]:
    return summarise([run_case(case, llm_for=llm_for, **options) for case in cases])
