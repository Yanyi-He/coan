"""Site-wide daily limits that hold under concurrency.

    if not quota.take("career.reviews", limit=30):
        raise DomainError(...)

`take` is one conditional UPDATE (`count = count + 1 WHERE count < limit`), so two requests can never
both take the last unit, whichever process they run in. Called inside a transaction, the unit is given
back automatically if that transaction rolls back.
"""

from __future__ import annotations

from datetime import date

from django.db.models import F
from django.utils import timezone

from .models import DailyCount


def take(key: str, *, limit: int, day: date | None = None) -> bool:
    day = day or timezone.localdate()
    if limit <= 0:
        return False
    DailyCount.objects.bulk_create([DailyCount(day=day, key=key)], ignore_conflicts=True)
    return bool(DailyCount.objects.filter(day=day, key=key, count__lt=limit).update(count=F("count") + 1))


def used(key: str, *, day: date | None = None) -> int:
    row = DailyCount.objects.filter(day=day or timezone.localdate(), key=key).first()
    return row.count if row else 0
