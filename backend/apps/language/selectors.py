from __future__ import annotations

import random
from datetime import date
from zoneinfo import ZoneInfo

from django.db.models import QuerySet
from django.utils import timezone

from .models import DailyExpression, WeeklyRead

TORONTO = ZoneInfo("America/Toronto")
PER_DAY = 8


def today() -> date:
    return timezone.now().astimezone(TORONTO).date()


def todays_expressions(day: date | None = None) -> list[DailyExpression]:
    """Eight reviewed expressions for the day: a shuffle seeded by the date, so everyone sees the same
    set all day and a different one tomorrow."""
    day = day or today()
    pool = list(DailyExpression.objects.filter(reviewed=True, is_active=True).order_by("pk"))
    random.Random(day.toordinal()).shuffle(pool)
    return pool[:PER_DAY]


def published() -> QuerySet[WeeklyRead]:
    return WeeklyRead.objects.filter(status=WeeklyRead.Status.PUBLISHED).select_related("source")


def latest(mode: str) -> WeeklyRead | None:
    return published().filter(mode=mode).order_by("-week").first()
