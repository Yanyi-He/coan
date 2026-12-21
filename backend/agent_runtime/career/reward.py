"""The reward of one tailoring run (docs/AGENT-PLATFORM.md §10):

    r = 0.5·accepted + 0.2·true at first try + 0.2·(final read and ATS gain) − λ·cost, scaled to [0, 1]

An edited line counts half: the member kept the idea and fixed the words. The weights come from settings.
"""

from __future__ import annotations

from collections.abc import Mapping

from pydantic import BaseModel

from .schemas import FinalResume, Round, Tailored

DEFAULT_WEIGHTS = {"accepted": 0.5, "truth": 0.2, "outcome": 0.2, "cost": 1.0}
FULL_ATS_GAIN = 0.15  # a gain of this much on the 0..1 ATS score counts as full marks
_VERDICT = {"advance": 1.0, "maybe": 0.5, "reject": 0.0}


class Reward(BaseModel):
    value: float
    accepted: float
    truth: float
    outcome: float
    cost: float


def reward(
    tailored: Tailored,
    final: FinalResume,
    rounds: list[Round],
    *,
    cost: float,
    weights: Mapping[str, float] = DEFAULT_WEIGHTS,
) -> Reward:
    offered = len(tailored.changes)
    accepted = (final.accepted + 0.5 * final.edited) / offered if offered else 0.0
    checked = sum(r.gates.checked for r in rounds)
    truth = sum(r.gates.first_pass for r in rounds) / checked if checked else 0.0
    read = sum(_VERDICT[a.verdict] for a in tailored.audits) / len(tailored.audits)
    gain = (final.ats.overall - tailored.gates.ats_before.overall) / FULL_ATS_GAIN
    outcome = 0.5 * read + 0.5 * min(1.0, max(0.0, gain))
    raw = weights["accepted"] * accepted + weights["truth"] * truth + weights["outcome"] * outcome
    full = weights["accepted"] + weights["truth"] + weights["outcome"]
    value = min(1.0, max(0.0, raw / full - weights["cost"] * cost))
    return Reward(
        value=round(value, 4),
        accepted=round(accepted, 4),
        truth=round(truth, 4),
        outcome=round(outcome, 4),
        cost=round(cost, 6),
    )
