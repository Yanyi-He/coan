"""Speaking practice with a local partner: 30 points, a few slots a week, first come first served."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import F
from django.urls import reverse
from django.utils import timezone

from apps.core.exceptions import Conflict, DomainError
from apps.core.permissions import ensure_verified
from apps.core.tasks import queue_email
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.points import services as points

from .models import SpeakingRequest, SpeakingWeek
from .pipeline.run import monday
from .selectors import today

PRICE = 30
UNASSIGNED_EXPIRY_DAYS = 7


def weekly_capacity() -> int:
    return int(getattr(settings, "LANGUAGE_SPEAKING_WEEKLY_SLOTS", 2))


def current_week() -> SpeakingWeek:
    week, _ = SpeakingWeek.objects.get_or_create(week=monday(today()), defaults={"capacity": weekly_capacity()})
    return week


def coordinators() -> list[Any]:
    staff = get_user_model().objects.filter(is_active=True, is_staff=True)
    return [u for u in staff if u.is_superuser or u.has_perm("language.change_speakingrequest")]


def _admin_url(req: SpeakingRequest) -> str:
    path = reverse("admin:language_speakingrequest_change", args=[req.pk])
    return f"{settings.WAGTAILADMIN_BASE_URL.rstrip('/')}{path}"


def request_session(user: Any, *, topic: str, level: str, availability: str, idempotency_key: str) -> SpeakingRequest:
    """Take a slot and spend 30 points in one transaction; either both happen or neither does."""
    ensure_verified(user)
    key = f"speaking:{idempotency_key}"
    existing = SpeakingRequest.objects.filter(user=user, points_txn__idempotency_key=key).first()
    if existing:
        return existing  # the same click arriving twice
    week = current_week()
    try:
        with transaction.atomic():
            if SpeakingRequest.objects.filter(user=user, week=week, status__in=SpeakingRequest.ACTIVE).exists():
                raise Conflict("You already have a speaking session this week.", code="already_requested")
            taken = SpeakingWeek.objects.filter(pk=week.pk, taken__lt=F("capacity")).update(taken=F("taken") + 1)
            if not taken:
                raise Conflict("This week's speaking slots are taken. New slots open on Monday.", code="slots_full")
            req = SpeakingRequest.objects.create(
                user=user, week=week, topic=topic, level=level, availability=availability
            )
            txn = points.spend(
                user, PRICE, rule_code="speaking_session", ref_type="speaking_request", ref_id=req.pk,
                idempotency_key=key, note=f"Speaking practice, week of {week.week}",
            )  # fmt: skip
            req.points_txn = txn
            req.save(update_fields=["points_txn", "updated_at"])
    except IntegrityError as exc:  # the partial unique index caught a concurrent double request
        raise Conflict("You already have a speaking session this week.", code="already_requested") from exc

    link = _admin_url(req)
    for staff in coordinators():
        notify(staff, Notification.Verb.SPEAKING_REQUEST, target_type="speaking_request", target_id=req.pk,
               data={"name": user.display_name or user.username, "admin_url": link})  # fmt: skip
    inbox = getattr(settings, "CONTACT_INBOX", "") or getattr(settings, "VOLUNTEER_INBOX", "")
    if inbox:
        queue_email("speaking_new_request", inbox, "en", {
            "id": req.pk, "topic": topic, "level": req.get_level_display(), "availability": availability,
            "week": str(week.week), "admin_url": link,
        })  # fmt: skip
    return req


def _release(req: SpeakingRequest, status: str) -> None:
    """Free the slot and refund the points. Caller holds the row lock."""
    req.status = status
    req.save(update_fields=["status", "updated_at"])
    SpeakingWeek.objects.filter(pk=req.week_id, taken__gt=0).update(taken=F("taken") - 1)
    if req.points_txn:
        points.refund(req.user, req.points_txn, rule_code="speaking_refund", note=f"Speaking practice {status}")


def cancel(user: Any, req_id: int) -> SpeakingRequest:
    with transaction.atomic():
        req = SpeakingRequest.objects.select_for_update().filter(pk=req_id, user=user).first()
        if req is None:
            raise DomainError("Speaking request not found.", code="not_found", status_code=404)
        if req.status != SpeakingRequest.Status.REQUESTED:
            raise Conflict("Only a request still waiting for a partner can be cancelled here.", code="not_cancellable")
        _release(req, SpeakingRequest.Status.CANCELLED)
    return req


def assign(req: SpeakingRequest, *, partner_name: str, partner_user: Any = None, scheduled_for: Any = None) -> None:
    with transaction.atomic():
        req = SpeakingRequest.objects.select_for_update().get(pk=req.pk)
        req.partner_name, req.partner_user, req.scheduled_for = partner_name, partner_user, scheduled_for
        req.status = SpeakingRequest.Status.MATCHED
        req.save()
    queue_email("speaking_matched", req.user.email, req.user.preferred_language or "en", {
        "name": req.user.display_name or req.user.username, "partner": partner_name,
        "when": timezone.localtime(scheduled_for).strftime("%Y-%m-%d %H:%M") if scheduled_for else "",
    })  # fmt: skip
    notify(req.user, Notification.Verb.SPEAKING_MATCHED, target_type="speaking_request", target_id=req.pk,
           data={"name": partner_name})  # fmt: skip


def expire_stale(now: Any = None) -> int:
    """Requests nobody picked up within a week: free the slot, refund, tell the member."""
    cutoff = (now or timezone.now()) - timedelta(days=UNASSIGNED_EXPIRY_DAYS)
    done = 0
    for pk in SpeakingRequest.objects.filter(
        status=SpeakingRequest.Status.REQUESTED, created_at__lt=cutoff
    ).values_list("pk", flat=True):
        with transaction.atomic():
            req = SpeakingRequest.objects.select_for_update().select_related("user").get(pk=pk)
            if req.status != SpeakingRequest.Status.REQUESTED:
                continue
            _release(req, SpeakingRequest.Status.EXPIRED)
            notify(
                req.user, Notification.Verb.SPEAKING_EXPIRED, target_type="speaking_request", target_id=req.pk, data={}
            )
            queue_email("speaking_expired", req.user.email, req.user.preferred_language or "en",
                        {"name": req.user.display_name or req.user.username})  # fmt: skip
            done += 1
    return done
