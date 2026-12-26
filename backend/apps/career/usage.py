"""Usage and quality of the résumé reviews of the last days, for the admin (docs/AGENT-PLATFORM.md §9).

Reviews are deleted after 30 days, so this is a window, not a history. Everything is counted from the rows
themselves: there is no second set of numbers that could drift away from them.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta
from statistics import mean
from typing import Any

from django.utils import timezone

from .models import ResumeReview


def _share(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None


def _avg(values: list[float]) -> float | None:
    return round(mean(values), 4) if values else None


def _seconds(review: ResumeReview) -> dict[str, float]:
    """Working time of each finished part. Waiting for the member does not count."""
    usage = review.usage or {}
    first, second = usage.get("review_budget"), usage.get("budget")
    if first is None:  # still in the first part
        first, second = second, None
    parts = (("review", first, "chair"), ("tailoring", second, "rewrite"))
    return {part: b["seconds"] for part, b, done in parts if b and done in review.artifacts}


def report(days: int = 30) -> dict[str, Any]:
    since = timezone.now() - timedelta(days=days)
    reviews = list(
        ResumeReview.objects.filter(created_at__gte=since)
        .only("created_at", "is_sample", "error_code", "phase", "usage", "artifacts", "inputs", "reward", "rating")
        .order_by("created_at")
    )
    real = [r for r in reviews if not r.is_sample]
    daily: dict[str, Counter[str]] = defaultdict(Counter)
    cost_by_day: dict[str, float] = defaultdict(float)
    seconds_by_day: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    seconds: dict[str, list[float]] = defaultdict(list)
    for r in real:
        day = f"{timezone.localtime(r.created_at):%Y-%m-%d}"
        daily[day]["started"] += 1
        daily[day]["reviewed"] += "chair" in r.artifacts
        daily[day]["tailored"] += "rewrite" in r.artifacts
        daily[day]["failed"] += bool(r.error_code)
        cost_by_day[day] += (r.usage or {}).get("cost", 0.0)
        for part, value in _seconds(r).items():
            seconds[part].append(value)
            seconds_by_day[day][part].append(value)
    reviewed = [r for r in real if "chair" in r.artifacts]
    asked = [r for r in real if r.phase == ResumeReview.Phase.TAILOR]
    tailored = [r for r in real if "rewrite" in r.artifacts]
    decided = [r for r in tailored if "confirm" in r.artifacts]
    return {
        "days": days,
        "samples": len(reviews) - len(real),
        "daily": [
            {
                "day": d,
                **daily[d],
                "cost": round(cost_by_day[d], 4),
                "review_rate": _share(daily[d]["reviewed"], daily[d]["started"]),
                "review_seconds": _avg(seconds_by_day[d]["review"]),
                "tailoring_seconds": _avg(seconds_by_day[d]["tailoring"]),
                "mean_cost": round(cost_by_day[d] / daily[d]["started"], 4),
            }
            for d in sorted(daily, reverse=True)
        ],
        "totals": {
            "started": len(real),
            "reviewed": _share(len(reviewed), len(real)),
            "tailoring_started": _share(len(asked), len(reviewed)),
            "tailored": _share(len(tailored), len(asked)),
            "decided": _share(len(decided), len(tailored)),
            "cost_per_run": _avg([(r.usage or {}).get("cost", 0.0) for r in real]),
            "review_seconds": _avg(seconds["review"]),
            "tailoring_seconds": _avg(seconds["tailoring"]),
            "rating": _avg([r.rating for r in real if r.rating]),
        },
        "errors": Counter(r.error_code for r in real if r.error_code).most_common(),
        "answers": _answers(asked),
        "quality": _quality(tailored, decided),
        "presets": _presets(decided),
    }


def _answers(runs: list[ResumeReview]) -> dict[str, Any]:
    given = [r.inputs.get("answers") or {} for r in runs]
    total = {k: sum(a.get(k, 0) for a in given) for k in ("asked", "yes", "no", "numbers_asked", "numbers")}
    return {
        "asked": total["asked"],
        "yes": _share(total["yes"], total["asked"]),
        "no": _share(total["no"], total["asked"]),
        "skipped": _share(total["asked"] - total["yes"] - total["no"], total["asked"]),
        "numbers_asked": total["numbers_asked"],
        "numbers": _share(total["numbers"], total["numbers_asked"]),
    }


def _quality(tailored: list[ResumeReview], decided: list[ResumeReview]) -> dict[str, Any]:
    checked = first = 0
    flags: Counter[str] = Counter()
    verdicts: Counter[str] = Counter()
    for r in tailored:
        for name, artifact in r.artifacts.items():
            if name.startswith("round_"):
                gates = artifact["gates"]
                checked, first = checked + gates["checked"], first + gates["first_pass"]
                # A rejected line can fail a retry with the same fault. Count affected lines once per round.
                flags.update(kind for kind, _ in {(f["kind"], f["path"]) for f in gates["flags"]})
        verdicts.update(a["verdict"] for a in r.artifacts["rewrite"]["audits"])
    finals = [r.artifacts["confirm"] for r in decided]
    kept, edited, refused = (sum(f[k] for f in finals) for k in ("accepted", "edited", "rejected"))
    offered = kept + edited + refused
    return {
        "first_pass": _share(first, checked),
        "flags": [(kind, n, _share(n, checked)) for kind, n in flags.most_common()],
        "verdicts": [(v, n, _share(n, sum(verdicts.values()))) for v, n in verdicts.most_common()],
        "accepted": _share(kept, offered),
        "edited": _share(edited, offered),
        "refused": _share(refused, offered),
    }


def _presets(decided: list[ResumeReview]) -> list[dict[str, Any]]:
    groups: dict[str, list[ResumeReview]] = defaultdict(list)
    for r in decided:
        groups[(r.inputs.get("choice") or {}).get("preset", "standard")].append(r)
    return [
        {
            "preset": name,
            "runs": len(runs),
            "reward": _avg([r.reward["value"] for r in runs if r.reward]),
            "rating": _avg([r.rating for r in runs if r.rating]),
        }
        for name, runs in sorted(groups.items())
    ]
