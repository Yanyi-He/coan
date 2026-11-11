"""Ranking functions (pure Python, unit-tested without a database)."""

from __future__ import annotations

import math

REDDIT_EPOCH = 1_134_028_003


def hot(score: int, created_ts: float) -> float:
    """Reddit's 'hot' rank: log-scaled votes plus a time term (12.5h per order of magnitude)."""
    order = math.log10(max(abs(score), 1))
    sign = 1 if score > 0 else -1 if score < 0 else 0
    seconds = created_ts - REDDIT_EPOCH
    return round(sign * order + seconds / 45000, 7)


def wilson_lower_bound(upvotes: int, downvotes: int, z: float = 1.281551565545) -> float:
    """Lower bound of the Wilson score interval (80% confidence) — Reddit's 'best' comment sort."""
    n = upvotes + downvotes
    if n == 0:
        return 0.0
    p = upvotes / n
    return (p + z * z / (2 * n) - z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)) / (1 + z * z / n)


def controversy(upvotes: int, downvotes: int) -> float:
    if upvotes <= 0 or downvotes <= 0:
        return 0.0
    magnitude = upvotes + downvotes
    balance = downvotes / upvotes if upvotes > downvotes else upvotes / downvotes
    return magnitude**balance
