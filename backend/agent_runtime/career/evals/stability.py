"""Does the same résumé get the same review? Runs one case several times and compares the answers.

A reviewer's level (1 to 5) may wobble by one between runs; `within_one` is the share of dimensions whose
highest and lowest level are at most one apart. The applicant-tracking score and the writing score are computed
in code from the résumé and the requirements read from the posting. For the same requirements they must be
identical, so `code_scores_repeat` compares runs that share them; `requirement_sets` says how many different
readings of the posting there were.
"""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from agent_runtime.career.pipeline import STAGES
from agent_runtime.harness import Budget, MemoryStore, execute

from .cases import Case
from .run import Options, context, in_parallel


def _requirements(artifacts: dict[str, Any]) -> str:
    jd = artifacts["analyze_jd"]
    rows = [(r["kind"], sorted(k.lower() for k in r["keywords"])) for r in jd["requirements"]]
    return json.dumps([jd["title"], sorted(rows)], ensure_ascii=False)


def run_once(case: Case, o: Options) -> dict[str, Any] | None:
    store = MemoryStore()
    budget = Budget(max_calls=24, max_tokens=120_000, max_seconds=480)
    try:
        execute(context(case, store, budget, o), STAGES)
    except Exception:  # counted as a failed run
        return None
    a = store.artifacts
    return {
        "fit": a["fit"]["verdict"],
        "scores": {f"{r['role']}.{s['dimension']}": s["value"] for r in a["panel"]["reviews"] for s in r["scores"]},
        "interview": {r["role"]: r["would_interview"] for r in a["panel"]["reviews"]},
        "requirements": _requirements(a),
        "ats": a["panel"]["ats"]["overall"],
        "writing": a["panel"]["writing"]["score"],
        "cost": budget.snapshot()["cost"],
    }


def summarise(case: str, runs: list[dict[str, Any] | None]) -> dict[str, Any]:
    done = [r for r in runs if r]
    levels: dict[str, list[int]] = defaultdict(list)
    votes: dict[str, set[str]] = defaultdict(set)
    code: dict[str, set[tuple[float, float]]] = defaultdict(set)
    for r in done:
        for dim, value in r["scores"].items():
            levels[dim].append(value)
        for role, vote in r["interview"].items():
            votes[role].add(vote)
        code[r["requirements"]].add((r["ats"], r["writing"]))
    spread = {dim: max(v) - min(v) for dim, v in levels.items() if len(v) == len(done) and len(v) >= 2}
    complete = len(done) == len(runs) and len(done) >= 2
    repeated = [k for k in code if sum(r["requirements"] == k for r in done) > 1]
    return {
        "case": case,
        "runs": f"{len(done)}/{len(runs)}",
        "within_one": round(sum(s <= 1 for s in spread.values()) / len(spread), 3) if spread else None,
        "identical": round(sum(s == 0 for s in spread.values()) / len(spread), 3) if spread else None,
        "wider": {dim: sorted(levels[dim]) for dim, s in sorted(spread.items()) if s > 1},
        "fit_verdicts": sorted({r["fit"] for r in done}),
        "interview_votes": {role: sorted(v) for role, v in sorted(votes.items())},
        "requirement_sets": len(code),
        "dimensions_compared": len(spread),
        "dimensions_missing": sorted(set(levels) - set(spread)),
        "code_scores_repeat": all(len(code[k]) == 1 for k in repeated) if repeated else None,
        "ats_identical": complete and len({r["ats"] for r in done}) == 1,
        "writing_identical": complete and len({r["writing"] for r in done}) == 1,
        "ats": sorted({r["ats"] for r in done}),
        "writing": sorted({r["writing"] for r in done}),
        "cost": round(sum(r["cost"] for r in done), 5),
    }


def repeat(cases: list[Case], times: int, o: Options) -> list[dict[str, Any]]:
    jobs = [case for case in cases for _ in range(times)]
    runs = in_parallel(lambda case: run_once(case, o), jobs, o)
    return [summarise(case.name, runs[n * times : (n + 1) * times]) for n, case in enumerate(cases)]
