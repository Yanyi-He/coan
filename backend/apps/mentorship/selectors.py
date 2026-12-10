from __future__ import annotations

from typing import Any

from django.db.models import Count, Exists, OuterRef, Q, QuerySet

from apps.core.translation import available_in

from .matching import MentorCandidate, Seeker, score
from .models import Match, MatchRequest, MentorshipProfile


def mentor_directory(
    *,
    industry: str | None = None,
    city: str | None = None,
    topic: str | None = None,
    language: str | None = None,
    q: str | None = None,
    ui_lang: str | None = None,
) -> QuerySet[MentorshipProfile]:
    """`language` is a language the mentor speaks; `ui_lang` keeps only profiles readable in the interface language."""
    qs = (
        MentorshipProfile.objects.filter(
            role=MentorshipProfile.Role.MENTOR, user__is_active=True, public_consent_at__isnull=False
        )
        .select_related("user")
        .annotate(active_matches=Count("mentor_matches", filter=Q(mentor_matches__status=Match.Status.ACTIVE)))
        .order_by("-is_open", "-updated_at")
    )
    if industry:
        qs = qs.filter(industry=industry)
    if city:
        qs = qs.filter(city__iexact=city)
    if topic:
        qs = qs.filter(offers__contains=[topic])
    if language:
        qs = qs.filter(languages__contains=[language])
    if q:
        text = Q(headline__icontains=q) | Q(occupation__icontains=q) | Q(bio__icontains=q)
        qs = qs.filter(text | Q(user__display_name__icontains=q) | Q(user__name_latin__icontains=q))
    if ui_lang:
        qs = qs.filter(available_in(ui_lang))
    return qs


def public_directory(
    *,
    role: str,
    topic: str | None = None,
    language: str | None = None,
    city: str | None = None,
    q: str | None = None,
    ui_lang: str | None = None,
) -> QuerySet[MentorshipProfile]:
    """Everyone who agreed to be listed, for either role. Mentees already matched drop off the list."""
    if role == MentorshipProfile.Role.MENTOR:
        return mentor_directory(topic=topic, language=language, city=city, q=q, ui_lang=ui_lang)
    active = Match.objects.filter(mentee_profile=OuterRef("pk"), status=Match.Status.ACTIVE)
    qs = (
        MentorshipProfile.objects.filter(
            role=MentorshipProfile.Role.MENTEE, user__is_active=True, public_consent_at__isnull=False
        )
        .annotate(matched=Exists(active))
        .filter(matched=False)
        .select_related("user")
        .order_by("-created_at")
    )
    if topic:
        qs = qs.filter(needs__contains=[topic])
    if language:
        qs = qs.filter(languages__contains=[language])
    if city:
        qs = qs.filter(city__iexact=city)
    if q:
        qs = qs.filter(
            Q(headline__icontains=q)
            | Q(bio__icontains=q)
            | Q(user__display_name__icontains=q)
            | Q(user__name_latin__icontains=q)
        )
    if ui_lang:
        qs = qs.filter(available_in(ui_lang))
    return qs


def recommended_mentors(user: Any, limit: int = 12) -> list[tuple[MentorshipProfile, float, dict[str, float]]]:
    mentee = MentorshipProfile.objects.filter(user=user, role=MentorshipProfile.Role.MENTEE).first()
    if mentee is None:
        return []
    seeker = Seeker(
        needs=frozenset(mentee.needs),
        city=mentee.city,
        province=mentee.province,
        languages=frozenset(mentee.languages),
        industry=mentee.industry,
    )
    ranked = []
    for mentor in mentor_directory().filter(is_open=True, is_sample=False).exclude(user=user)[:300]:
        total, parts = score(
            seeker,
            MentorCandidate(
                offers=frozenset(mentor.offers),
                city=mentor.city,
                province=mentor.province,
                languages=frozenset(mentor.languages),
                industry=mentor.industry,
                capacity=mentor.capacity,
                active_matches=mentor.active_matches,
            ),
        )
        if total > 0:
            ranked.append((mentor, total, parts))
    ranked.sort(key=lambda r: r[1], reverse=True)
    return ranked[:limit]


def matches_for_user(user: Any) -> QuerySet[Match]:
    return (
        Match.objects.filter(Q(mentor_profile__user=user) | Q(mentee_profile__user=user))
        .select_related("mentor_profile__user", "mentee_profile__user")
        .order_by("status", "-started_at")
    )


def requests_for_user(user: Any) -> dict[str, QuerySet[MatchRequest]]:
    base = MatchRequest.objects.select_related("mentor_profile__user", "mentee_profile__user")
    return {
        "incoming": base.filter(mentor_profile__user=user).order_by("status", "-created_at")[:50],
        "outgoing": base.filter(mentee_profile__user=user).order_by("status", "-created_at")[:50],
    }


def public_stats() -> dict[str, int]:
    listed = MentorshipProfile.objects.filter(public_consent_at__isnull=False, user__is_active=True)
    return {
        "mentors": listed.filter(role="mentor").count(),
        "open_mentors": listed.filter(role="mentor", is_open=True).count(),
        "mentees": public_directory(role="mentee").count(),
        "matches": Match.objects.count(),
    }
