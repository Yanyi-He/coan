from __future__ import annotations

from typing import Any

from django.utils import timezone

from .models import Notification


def notify(
    recipient: Any,
    verb: str,
    *,
    actor: Any = None,
    target_type: str = "",
    target_id: Any = "",
    data: dict[str, Any] | None = None,
) -> Notification | None:
    if actor is not None and getattr(actor, "pk", None) == recipient.pk:
        return None  # never notify people about their own actions
    return Notification.objects.create(
        recipient=recipient,
        actor=actor,
        verb=verb,
        target_type=target_type,
        target_id=str(target_id),
        data=data or {},
    )


def mark_read(user: Any, ids: list[int] | None = None) -> int:
    qs = Notification.objects.filter(recipient=user, read_at__isnull=True)
    if ids:
        qs = qs.filter(pk__in=ids)
    return qs.update(read_at=timezone.now())
