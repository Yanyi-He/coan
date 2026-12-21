"""The site-wide spend governor for model calls (docs/adr/0006-model-gateway.md).

agent_runtime.gateway reserves an upper bound of every request's cost here before sending it and
settles the real cost afterwards. The reservation is one conditional UPDATE on today's "*" row:

    UPDATE agent_spendday SET reserved_micros = reserved_micros + :x
    WHERE day = :today AND feature = '*' AND spent_micros + reserved_micros + :x <= :limit

so concurrent requests from any number of processes can never push the day past the limit, apart from
the estimation error of requests in flight (the estimate is an upper bound by design). A process that
dies between reserve and settle leaves its reservation held until the day ends: the cap fails closed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Any

from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone

from agent_runtime.gateway import BudgetExceeded, Usage

from .models import SpendDay

MICROS = 1_000_000


def _create(day: date, feature: str) -> None:
    SpendDay.objects.bulk_create([SpendDay(day=day, feature=feature)], ignore_conflicts=True)


def _update(day: date, feature: str, condition: dict[str, Any] | None = None, **changes: Any) -> int:
    """UPDATE one day's row; the first write of a day creates the row and tries again."""
    rows = SpendDay.objects.filter(day=day, feature=feature)
    done = rows.filter(**(condition or {})).update(**changes)
    if not done and not rows.exists():
        _create(day, feature)
        done = rows.filter(**(condition or {})).update(**changes)
    return done


def share_allows(feature: str, limit: float, *, keep_free: float) -> bool:
    """Whether a feature that is nice to have may still spend today: under its own daily share, and with
    more than `keep_free` of the site's budget left for the features people wait on (résumé reviews).

    Checked before a call, not reserved, so a few calls in flight can pass the share by their own cost.
    The site-wide cap below is the hard limit."""
    from django.conf import settings

    row = SpendDay.objects.filter(day=timezone.localdate(), feature=feature).first()
    if row and row.spent_micros >= limit * MICROS:
        return False
    return limit > 0 and DatabaseGovernor(settings.AGENT["DAILY_SPEND_LIMIT"]).headroom() > keep_free


@dataclass(frozen=True)
class Reservation:
    day: date
    micros: int


class DatabaseGovernor:
    def __init__(self, limit: float) -> None:
        self.limit_micros = max(0, int(limit * MICROS))

    def reserve(self, amount: float) -> Reservation:
        micros = max(1, math.ceil(amount * MICROS))
        day = timezone.localdate()
        held = _update(
            day,
            SpendDay.TOTAL,
            {"spent_micros__lte": self.limit_micros - micros - F("reserved_micros")},
            reserved_micros=F("reserved_micros") + micros,
        )
        if not held:
            raise BudgetExceeded("spend")
        return Reservation(day, micros)

    def settle(self, reservation: Any, usage: Usage, *, feature: str) -> None:
        spent = round(usage.cost * MICROS)
        counts = {
            "requests": F("requests") + 1,
            "input_tokens": F("input_tokens") + usage.input_tokens,
            "cached_input_tokens": F("cached_input_tokens") + usage.cached_input_tokens,
            "output_tokens": F("output_tokens") + usage.output_tokens,
            "spent_micros": F("spent_micros") + spent,
        }
        with transaction.atomic():
            _update(
                reservation.day, SpendDay.TOTAL, reserved_micros=F("reserved_micros") - reservation.micros, **counts
            )
            _update(reservation.day, feature, **counts)

    def snapshot(self, day: date | None = None) -> dict[str, Any]:
        day = day or timezone.localdate()
        rows = {r.feature: r for r in SpendDay.objects.filter(day=day)}
        total = rows.get(SpendDay.TOTAL)
        return {
            "day": day.isoformat(),
            "limit": self.limit_micros / MICROS,
            "spent": (total.spent_micros if total else 0) / MICROS,
            "reserved": (total.reserved_micros if total else 0) / MICROS,
            "requests": total.requests if total else 0,
            "features": {
                f: {
                    "spent": r.spent_micros / MICROS,
                    "requests": r.requests,
                    "cached_input_tokens": r.cached_input_tokens,
                }
                for f, r in rows.items()
                if f != SpendDay.TOTAL
            },
        }

    def headroom(self) -> float:
        day = timezone.localdate()
        row = SpendDay.objects.filter(day=day, feature=SpendDay.TOTAL).aggregate(
            s=Sum("spent_micros"), r=Sum("reserved_micros")
        )
        return (self.limit_micros - (row["s"] or 0) - (row["r"] or 0)) / MICROS
