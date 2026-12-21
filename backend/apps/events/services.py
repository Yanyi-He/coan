"""Event lifecycle and concurrency-safe registration.

Registration invariants (enforced by the database, not by Python checks):
  * one active registration per (event, user)  — partial unique index
  * registered_count <= capacity               — CHECK constraint
  * seats are claimed with a conditional UPDATE, so concurrent requests can
    never oversell even without row locks.
"""

from __future__ import annotations

import secrets
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone
from django.utils.text import slugify

from apps.core.exceptions import Conflict, DomainError
from apps.core.fields import tr
from apps.core.permissions import ensure_verified, is_moderator
from apps.core.tasks import queue_email
from apps.core.translate import request_bilingual
from apps.core.translation import merge_halves
from apps.notifications.models import Notification
from apps.notifications.services import notify

from . import signals
from .ics import build_ics
from .models import Event, Registration
from .payments import get_payment_provider

EDITABLE_FIELDS = {
    "title",
    "summary",
    "body",
    "category",
    "language",
    "starts_at",
    "ends_at",
    "venue_name",
    "address",
    "city",
    "is_online",
    "online_url",
    "capacity",
    "waitlist_enabled",
    "price_cents",
    "contact_name",
    "contact_email",
    "contact_phone",
}


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------
def _unique_slug(title: dict[str, str]) -> str:
    base = slugify(title.get("en") or "") or "event"
    return f"{base[:60]}-{secrets.token_hex(3)}"


@transaction.atomic
def create_event(user: Any, data: dict[str, Any]) -> Event:
    ensure_verified(user)
    if data["ends_at"] <= data["starts_at"]:
        raise DomainError("The end time must be after the start time.", code="invalid_time")
    if data["starts_at"] <= timezone.now():
        raise DomainError("Choose a start time in the future.", code="start_in_past")
    official = user.is_staff
    event = Event.objects.create(
        slug=_unique_slug(data["title"]),
        organizer=user,
        origin=Event.Origin.OFFICIAL if official else Event.Origin.COMMUNITY,
        approved_by=user if official else None,
        approved_at=timezone.now() if official else None,
        **{k: v for k, v in data.items() if k in EDITABLE_FIELDS},
    )
    request_bilingual(event)
    signals.event_proposed.send(sender=Event, event=event)
    return event


@transaction.atomic
def update_event(event: Event, user: Any, data: dict[str, Any]) -> Event:
    event = Event.objects.select_for_update().get(pk=event.pk)
    if event.organizer_id != user.pk and not user.is_staff:
        raise DomainError("Only the organizer can edit this event.", code="forbidden", status_code=403)
    if "capacity" in data and data["capacity"] < event.registered_count:
        raise DomainError("Capacity can't be lower than the number of confirmed attendees.", code="capacity_too_low")
    for key, value in data.items():
        if key in Event.BILINGUAL_FIELDS:
            setattr(event, key, merge_halves(getattr(event, key), value))
        elif key in EDITABLE_FIELDS:
            setattr(event, key, value)
    if event.ends_at <= event.starts_at:
        raise DomainError("The end time must be after the start time.", code="invalid_time")
    event.save()
    request_bilingual(event)
    if "capacity" in data:
        _promote_waitlist(event)
    return event


@transaction.atomic
def approve_event(staff: Any, event: Event) -> Event:
    """Endorse a community event: it becomes official and gains email services."""
    if not staff.is_staff:
        raise DomainError("Staff only.", code="forbidden", status_code=403)
    event = Event.objects.select_for_update().get(pk=event.pk)
    if event.origin == Event.Origin.OFFICIAL:
        return event
    event.origin = Event.Origin.OFFICIAL
    event.approved_by = staff
    event.approved_at = timezone.now()
    event.save(update_fields=["origin", "approved_by", "approved_at", "updated_at"])
    signals.event_approved.send(sender=Event, event=event)
    if event.organizer:
        notify(
            event.organizer,
            Notification.Verb.EVENT_APPROVED,
            actor=staff,
            target_type="event",
            target_id=event.slug,
            data={"title": event.title},
        )
        lang = event.organizer.preferred_language
        queue_email(
            "event_approved",
            event.organizer.email,
            lang,
            {
                "name": event.organizer.name,
                "title": tr(event.title, lang),
                "cta_url": f"{settings.SITE_URL}/{lang}/events/{event.slug}",
                "cta_label": "查看活动" if lang == "zh" else "View event",
            },
        )
    return event


@transaction.atomic
def remove_event(staff: Any, event: Event, reason: str = "") -> None:
    if not is_moderator(staff):
        raise DomainError("Moderators only.", code="forbidden", status_code=403)
    _close_event(event, Event.Status.REMOVED, actor=staff, reason=reason)
    signals.event_removed.send(sender=Event, event=event)


@transaction.atomic
def cancel_event(user: Any, event: Event, reason: str = "") -> None:
    if event.organizer_id != user.pk and not user.is_staff:
        raise DomainError("Only the organizer can cancel this event.", code="forbidden", status_code=403)
    _close_event(event, Event.Status.CANCELLED, actor=user, reason=reason)


def _close_event(event: Event, status: str, *, actor: Any, reason: str) -> None:
    event = Event.objects.select_for_update().get(pk=event.pk)
    event.status = status
    event.save(update_fields=["status", "updated_at"])
    regs = list(event.registrations.filter(status__in=Registration.ACTIVE).select_related("user"))
    Registration.objects.filter(pk__in=[r.pk for r in regs]).update(
        status=Registration.Status.CANCELLED, cancelled_at=timezone.now()
    )
    for reg in regs:
        notify(
            reg.user,
            Notification.Verb.EVENT_CANCELLED,
            actor=actor,
            target_type="event",
            target_id=event.slug,
            data={"title": event.title},
        )
        if event.is_official:
            _email(reg, "event_cancelled", extra={"reason": reason})


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------
def register(user: Any, event: Event, *, note: str = "") -> Registration:
    ensure_verified(user)
    if event.status != Event.Status.PUBLISHED:
        raise DomainError("Registration is closed for this event.", code="registration_closed")
    if event.starts_at <= timezone.now():
        raise DomainError("This event has already started.", code="event_started")

    try:
        with transaction.atomic():
            reg = Registration.objects.create(event=event, user=user, note=note, status=Registration.Status.WAITLISTED)
            got_seat = Event.objects.filter(
                pk=event.pk, status=Event.Status.PUBLISHED, registered_count__lt=F("capacity")
            ).update(registered_count=F("registered_count") + 1)

            if not got_seat:
                if not event.waitlist_enabled:
                    raise Conflict("This event is full.", code="event_full")
                reg.save(update_fields=["status"])
                _after_waitlisted(reg)
                return reg

            if event.price_cents:
                _start_payment(reg)
            else:
                reg.status = Registration.Status.CONFIRMED
                reg.save(update_fields=["status"])
            _after_confirmed(reg)
            return reg
    except IntegrityError as exc:
        existing = Registration.objects.filter(event=event, user=user, status__in=Registration.ACTIVE).first()
        raise Conflict(
            "You're already registered for this event.",
            code="already_registered",
            extra={"status": existing.status if existing else None},
        ) from exc


def _start_payment(reg: Registration) -> None:
    event = reg.event
    result = get_payment_provider().create_payment(
        registration_id=reg.pk,
        amount_cents=event.price_cents,
        currency=event.currency,
        description=tr(event.title, "en"),
        customer_email=reg.user.email,
    )
    reg.payment_ref = result.reference
    if result.status == "succeeded":
        reg.status, reg.payment_status = Registration.Status.CONFIRMED, Registration.Payment.PAID
    elif result.status == "deferred":
        reg.status, reg.payment_status = Registration.Status.CONFIRMED, Registration.Payment.AT_DOOR
    else:
        reg.status, reg.payment_status = Registration.Status.PENDING_PAYMENT, Registration.Payment.PENDING
    reg.save(update_fields=["status", "payment_status", "payment_ref"])


@transaction.atomic
def mark_paid(payment_ref: str) -> Registration:
    """Webhook entry point for online payment providers."""
    reg = Registration.objects.select_for_update().get(payment_ref=payment_ref)
    if reg.status == Registration.Status.PENDING_PAYMENT:
        reg.status, reg.payment_status = Registration.Status.CONFIRMED, Registration.Payment.PAID
        reg.save(update_fields=["status", "payment_status"])
        _after_confirmed(reg)
    return reg


@transaction.atomic
def cancel_registration(user: Any, event: Event) -> Registration:
    reg = (
        Registration.objects.select_for_update().filter(event=event, user=user, status__in=Registration.ACTIVE).first()
    )
    if reg is None:
        raise DomainError("You're not registered for this event.", code="not_registered", status_code=404)
    held_seat = reg.status in (Registration.Status.CONFIRMED, Registration.Status.PENDING_PAYMENT)
    reg.status = Registration.Status.CANCELLED
    reg.cancelled_at = timezone.now()
    reg.save(update_fields=["status", "cancelled_at"])
    if held_seat:
        Event.objects.filter(pk=event.pk).update(registered_count=F("registered_count") - 1)
        _promote_waitlist(event)
    return reg


def _promote_waitlist(event: Event) -> None:
    """Fill free seats from the waitlist in arrival order (call inside a transaction)."""
    while True:
        nxt = (
            Registration.objects.select_for_update(skip_locked=True)
            .filter(event=event, status=Registration.Status.WAITLISTED)
            .order_by("created_at")
            .first()
        )
        if nxt is None:
            return
        got_seat = Event.objects.filter(pk=event.pk, registered_count__lt=F("capacity")).update(
            registered_count=F("registered_count") + 1
        )
        if not got_seat:
            return
        nxt.status = Registration.Status.CONFIRMED
        nxt.save(update_fields=["status"])
        notify(
            nxt.user,
            Notification.Verb.EVENT_PROMOTED,
            target_type="event",
            target_id=event.slug,
            data={"title": event.title},
        )
        if event.is_official:
            _email(nxt, "event_promoted")


@transaction.atomic
def check_in(operator: Any, token: str) -> Registration:
    reg = Registration.objects.select_for_update().select_related("event", "user").filter(checkin_token=token).first()
    if reg is None:
        raise DomainError("This code isn't valid.", code="invalid_code", status_code=404)
    event = reg.event
    if event.organizer_id != operator.pk and not operator.is_staff:
        raise DomainError("Only organizers can check people in.", code="forbidden", status_code=403)
    if reg.status != Registration.Status.CONFIRMED:
        raise DomainError("This registration isn't confirmed.", code="not_confirmed")
    if reg.checked_in_at is None:
        reg.checked_in_at = timezone.now()
        reg.save(update_fields=["checked_in_at"])
        signals.attendee_checked_in.send(sender=Registration, registration=reg)
    return reg


@transaction.atomic
def complete_event(event: Event) -> Event:
    event = Event.objects.select_for_update().get(pk=event.pk)
    if event.status != Event.Status.PUBLISHED:
        return event
    event.status = Event.Status.COMPLETED
    event.save(update_fields=["status", "updated_at"])
    attended = event.registrations.filter(checked_in_at__isnull=False).count()
    if attended >= settings.EVENT_HOSTED_MIN_ATTENDEES:
        signals.event_hosted.send(sender=Event, event=event)
    return event


# ---------------------------------------------------------------------------
# Side effects
# ---------------------------------------------------------------------------
def waitlist_position(reg: Registration) -> int | None:
    if reg.status != Registration.Status.WAITLISTED:
        return None
    return Registration.objects.filter(
        event_id=reg.event_id, status=Registration.Status.WAITLISTED, created_at__lte=reg.created_at
    ).count()


def _after_confirmed(reg: Registration) -> None:
    notify(
        reg.user,
        Notification.Verb.EVENT_CONFIRMED,
        target_type="event",
        target_id=reg.event.slug,
        data={"title": reg.event.title},
    )
    if reg.event.is_official:
        _email(reg, "event_registration", with_ics=True)


def _after_waitlisted(reg: Registration) -> None:
    notify(
        reg.user,
        Notification.Verb.EVENT_WAITLISTED,
        target_type="event",
        target_id=reg.event.slug,
        data={"title": reg.event.title},
    )
    if reg.event.is_official:
        _email(reg, "event_waitlisted", extra={"position": str(waitlist_position(reg))})


def _where(event: Event, lang: str) -> str:
    if event.is_online:
        return "线上（链接见活动页面）" if lang == "zh" else "Online (link on the event page)"
    return ", ".join(p for p in (event.venue_name, event.address, event.city) if p)


def _when(event: Event, lang: str) -> str:
    start = timezone.localtime(event.starts_at)
    end = timezone.localtime(event.ends_at)
    if lang == "zh":
        return f"{start:%Y年%m月%d日 %H:%M}–{end:%H:%M}（多伦多时间）"
    return f"{start:%A, %B %d, %Y, %I:%M %p}–{end:%I:%M %p} ET"


def _email(reg: Registration, template: str, *, with_ics: bool = False, extra: dict[str, str] | None = None) -> None:
    event, user = reg.event, reg.user
    lang = user.preferred_language
    url = f"{settings.SITE_URL}/{lang}/events/{event.slug}"
    ctx = {
        "name": user.name,
        "title": tr(event.title, lang),
        "when": _when(event, lang),
        "where": _where(event, lang),
        "contact": " / ".join(p for p in (event.contact_name, event.contact_email, event.contact_phone) if p),
        "price": f"${event.price_cents / 100:.2f} {event.currency}" if event.price_cents else "",
        "cta_url": url,
        "cta_label": "查看活动" if lang == "zh" else "View event",
        **(extra or {}),
    }
    attachments = []
    if with_ics:
        ics = build_ics(
            uid=f"event-{event.pk}-reg-{reg.pk}@{settings.SITE_DOMAIN}",
            title=ctx["title"],
            description=tr(event.summary, lang),
            location=ctx["where"],
            starts_at=event.starts_at,
            ends_at=event.ends_at,
            url=url,
            organizer_email=event.contact_email,
        )
        attachments.append({"filename": "event.ics", "content": ics, "mimetype": "text/calendar"})
    queue_email(template, user.email, lang, ctx, attachments)


def send_reminder(event: Event) -> int:
    regs = event.registrations.filter(status=Registration.Status.CONFIRMED).select_related("user", "event")
    for reg in regs:
        _email(reg, "event_reminder")
    Event.objects.filter(pk=event.pk).update(reminder_sent_at=timezone.now())
    return len(regs)
