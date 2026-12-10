from __future__ import annotations

from typing import Any

from django.db.models import OuterRef, Q, QuerySet, Subquery
from django.utils import timezone

from apps.core.fields import has_text_in

from .models import Event, Registration


def with_my_registration(qs: QuerySet[Event], user: Any) -> QuerySet[Event]:
    if not (user and user.is_authenticated):
        return qs
    mine = Registration.objects.filter(event=OuterRef("pk"), user=user, status__in=Registration.ACTIVE).values(
        "status"
    )[:1]
    return qs.annotate(my_status=Subquery(mine))


def event_list(
    *,
    user: Any = None,
    origin: str | None = None,
    when: str = "upcoming",
    category: str | None = None,
    city: str | None = None,
    online: str | None = None,
    q: str | None = None,
    mine: bool = False,
    lang: str = "en",
) -> QuerySet[Event]:
    now = timezone.now()
    qs = Event.objects.select_related("organizer")
    if mine and user and user.is_authenticated:
        qs = qs.filter(organizer=user).exclude(status=Event.Status.REMOVED)
    else:
        # Only events with a title in the interface language; organisers always see their own
        visible = has_text_in("title", lang)
        if user is not None and user.is_authenticated:
            visible |= Q(organizer=user)
        qs = qs.filter(visible, status__in=[Event.Status.PUBLISHED, Event.Status.COMPLETED])
    if when == "upcoming":
        qs = qs.filter(ends_at__gte=now).order_by("starts_at")
    elif when == "past":
        qs = qs.filter(ends_at__lt=now).order_by("-starts_at")
    if origin in {Event.Origin.OFFICIAL, Event.Origin.COMMUNITY}:
        qs = qs.filter(origin=origin)
    if category:
        qs = qs.filter(category=category)
    if city:
        qs = qs.filter(city__iexact=city)
    if online in {"1", "0"}:
        qs = qs.filter(is_online=online == "1")
    if q:
        q = q.strip()[:100]
        qs = qs.filter(
            Q(title__en__icontains=q)
            | Q(title__zh__icontains=q)
            | Q(summary__en__icontains=q)
            | Q(summary__zh__icontains=q)
        )
    return with_my_registration(qs, user)


def upcoming_events(limit: int = 3, origin: str | None = Event.Origin.OFFICIAL, *, lang: str = "en") -> list[Event]:
    qs = Event.objects.filter(has_text_in("title", lang), status=Event.Status.PUBLISHED, starts_at__gte=timezone.now())
    if origin:
        qs = qs.filter(origin=origin)
    return list(qs.order_by("starts_at")[:limit])


def registrations_for_user(user: Any, *, upcoming_only: bool = False) -> QuerySet[Registration]:
    qs = Registration.objects.filter(user=user).select_related("event").order_by("event__starts_at")
    if upcoming_only:
        qs = qs.filter(event__ends_at__gte=timezone.now(), status__in=Registration.ACTIVE)
    return qs


def attendees(event: Event) -> QuerySet[Registration]:
    return (
        event.registrations.filter(status__in=Registration.ACTIVE)
        .select_related("user")
        .order_by("status", "created_at")
    )
