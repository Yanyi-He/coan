from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.conf import settings
from django.db.models import QuerySet, Sum
from django.utils import timezone

from apps.accounts.avatars import default_preset_for, preset_url
from apps.core.names import name_in

from .models import PointTransaction


def recent_ledger(user: Any, limit: int = 20) -> QuerySet[PointTransaction]:
    return PointTransaction.objects.filter(user=user).order_by("-created_at", "-id")[:limit]


def ledger(user: Any) -> QuerySet[PointTransaction]:
    return PointTransaction.objects.filter(user=user).order_by("-created_at", "-id")


def _avatar(path: str, preset: str, username: str) -> str | None:
    return f"{settings.MEDIA_URL}{path}" if path else preset_url(preset or default_preset_for(username))


def monthly_leaderboard(limit: int = 10, *, lang: str = "en") -> list[dict[str, Any]]:
    since = timezone.now() - timedelta(days=30)
    rows = (
        PointTransaction.objects.filter(created_at__gte=since, delta__gt=0, user__is_active=True)
        .exclude(rule_code__in=["signup", "redemption_refund"])
        .values(
            "user_id", "user__username", "user__display_name", "user__name_latin", "user__avatar", "user__avatar_preset"
        )
        .annotate(points=Sum("delta"))
        .order_by("-points")[:limit]
    )
    return [
        {
            "user_id": r["user_id"],
            "username": r["user__username"],
            "display_name": name_in(r["user__display_name"], r["user__name_latin"], r["user__username"], lang),
            "avatar": _avatar(r["user__avatar"], r["user__avatar_preset"], r["user__username"]),
            "points": r["points"],
        }
        for r in rows
    ]
