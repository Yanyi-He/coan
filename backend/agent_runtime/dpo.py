"""Build preference pairs from logged turns for DPO / reward-model training.

Two answers form a pair when their queries are near-duplicates (token Jaccard
≥ threshold) and their rewards differ by at least ``margin``; the higher-reward
answer is "chosen".
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from .text import jaccard


@dataclass(frozen=True)
class LoggedTurn:
    id: int
    query: str
    answer: str
    reward: float
    lang: str


def preference_pairs(
    turns: Iterable[LoggedTurn], *, threshold: float = 0.6, margin: float = 0.3
) -> Iterator[dict[str, object]]:
    items = sorted(turns, key=lambda t: t.id)
    for i, a in enumerate(items):
        for b in items[i + 1 :]:
            if a.lang != b.lang or abs(a.reward - b.reward) < margin:
                continue
            if jaccard(a.query, b.query) < threshold:
                continue
            chosen, rejected = (a, b) if a.reward > b.reward else (b, a)
            yield {
                "prompt": chosen.query,
                "chosen": chosen.answer,
                "rejected": rejected.answer,
                "meta": {
                    "chosen_id": chosen.id,
                    "rejected_id": rejected.id,
                    "reward_gap": round(chosen.reward - rejected.reward, 3),
                },
            }
