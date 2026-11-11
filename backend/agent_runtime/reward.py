"""Turns heterogeneous feedback into one scalar reward in [0, 1]."""

from __future__ import annotations

from dataclasses import dataclass

WEIGHTS = {"explicit": 0.60, "critic": 0.25, "implicit": 0.15}
LATENCY_BUDGET_MS = 12_000
COST_PENALTY = 0.05


@dataclass(frozen=True)
class RewardSignals:
    rating: int | None = None  # +1 / -1 from the thumbs, None if not given
    critic_score: float | None = None  # groundedness critic in [0, 1]
    rephrased: bool = False  # next message re-asks the same thing → dissatisfaction
    citation_clicked: bool = False  # opened a source → engagement
    continued: bool = False  # asked a follow-up on a new topic
    latency_ms: int = 0


def implicit_score(s: RewardSignals) -> float | None:
    if s.rephrased:
        return 0.0
    if s.citation_clicked:
        return 1.0
    if s.continued:
        return 0.7
    return None


def compute_reward(s: RewardSignals) -> float:
    parts: dict[str, float] = {}
    if s.rating is not None:
        parts["explicit"] = 1.0 if s.rating > 0 else 0.0
    if s.critic_score is not None:
        parts["critic"] = max(0.0, min(1.0, s.critic_score))
    implicit = implicit_score(s)
    if implicit is not None:
        parts["implicit"] = implicit
    if not parts:
        return 0.5
    total_w = sum(WEIGHTS[k] for k in parts)
    reward = sum(WEIGHTS[k] * v for k, v in parts.items()) / total_w
    reward -= COST_PENALTY * min(s.latency_ms / LATENCY_BUDGET_MS, 1.0)
    return round(max(0.0, min(1.0, reward)), 4)
