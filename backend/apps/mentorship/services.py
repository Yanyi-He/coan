from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts import services as account_services
from apps.core.exceptions import Conflict, DomainError
from apps.core.permissions import ensure_verified
from apps.core.places import normalize_city
from apps.core.tasks import queue_email
from apps.core.translate import request_translation
from apps.core.translation import detect_source_language
from apps.notifications.models import Notification
from apps.notifications.services import notify

from . import signals
from .models import Match, MatchRequest, MentorshipProfile

MAX_PENDING_REQUESTS = 3
PROFILE_FIELDS = {
    "headline",
    "education",
    "occupation",
    "industry",
    "immigration_status",
    "gender",
    "age_range",
    "city",
    "province",
    "years_in_canada",
    "languages",
    "offers",
    "needs",
    "bio",
    "contact_method",
    "contact_value",
    "capacity",
    "is_open",
}


@transaction.atomic
def upsert_profile(user: Any, role: str, data: dict[str, Any]) -> tuple[MentorshipProfile, bool]:
    """Create or update a mentor/mentee profile.

    Listing is public, so a new profile needs explicit consent to show the nickname, avatar,
    headline, introduction, topics, city and languages. The nickname and avatar belong to the
    account and can be changed here in the same transaction.
    """
    ensure_verified(user)
    clean = {k: v for k, v in data.items() if k in PROFILE_FIELDS}
    if "city" in clean:
        clean["city"] = normalize_city(clean["city"])
    if role == MentorshipProfile.Role.MENTOR and not clean.get("offers", True):
        raise DomainError("Tell mentees at least one thing you can help with.", code="offers_required")
    if role == MentorshipProfile.Role.MENTEE:
        clean["capacity"] = 1
    existing = MentorshipProfile.objects.filter(user=user, role=role).only("public_consent_at").first()
    consent = bool(data.get("public_consent"))
    if not consent and (existing is None or existing.public_consent_at is None):
        raise DomainError(
            "Please agree to your profile being shown publicly. Contact details stay private.",
            code="public_consent_required",
        )
    if consent and (existing is None or existing.public_consent_at is None):
        clean["public_consent_at"] = timezone.now()

    account = {k: data[k] for k in ("display_name", "avatar_preset") if data.get(k)}
    if account:
        account_services.update_profile(user, account)

    profile, created = MentorshipProfile.objects.update_or_create(user=user, role=role, defaults=clean)
    profile.text_language = detect_source_language(*profile.source_text().values())
    profile.refresh_langs()  # an edited profile is shown in its new language until translated again
    profile.save(update_fields=["text_language", "langs"])
    request_translation(profile)
    if created:
        signals.profile_registered.send(sender=MentorshipProfile, profile=profile)
    return profile, created


def active_match_for_mentee(profile: MentorshipProfile) -> Match | None:
    return Match.objects.filter(mentee_profile=profile, status=Match.Status.ACTIVE).first()


@transaction.atomic
def request_mentor(user: Any, mentor_profile: MentorshipProfile, message: str) -> MatchRequest:
    ensure_verified(user)
    mentee = MentorshipProfile.objects.filter(user=user, role=MentorshipProfile.Role.MENTEE).first()
    if mentee is None:
        raise DomainError("Create your mentee profile first.", code="mentee_profile_required")
    if mentor_profile.role != MentorshipProfile.Role.MENTOR or not mentor_profile.is_open or mentor_profile.is_sample:
        raise DomainError("This mentor isn't taking new mentees.", code="mentor_unavailable")
    if mentor_profile.user_id == user.pk:
        raise DomainError("You can't request yourself.", code="self_request")
    if active_match_for_mentee(mentee):
        raise Conflict("You already have a mentor. End that match before requesting another.", code="already_matched")
    pending = MatchRequest.objects.filter(mentee_profile=mentee, status=MatchRequest.Status.PENDING).count()
    if pending >= MAX_PENDING_REQUESTS:
        raise DomainError(
            f"You can have up to {MAX_PENDING_REQUESTS} open requests at a time.", code="too_many_requests"
        )
    try:
        with transaction.atomic():
            req = MatchRequest.objects.create(
                mentee_profile=mentee, mentor_profile=mentor_profile, message=message.strip()
            )
    except IntegrityError as exc:
        raise Conflict("You've already sent this mentor a request.", code="duplicate_request") from exc
    notify(
        mentor_profile.user,
        Notification.Verb.MENTOR_REQUEST,
        actor=user,
        target_type="match_request",
        target_id=req.pk,
        data={"excerpt": req.message[:120]},
    )
    return req


@transaction.atomic
def respond(user: Any, request_id: int, *, accept: bool) -> MatchRequest:
    req = (
        MatchRequest.objects.select_for_update()
        .select_related("mentor_profile__user", "mentee_profile__user")
        .get(pk=request_id)
    )
    if req.mentor_profile.user_id != user.pk:
        raise DomainError("Only the mentor can respond.", code="forbidden", status_code=403)
    if req.status != MatchRequest.Status.PENDING:
        raise Conflict("This request was already answered.", code="request_closed")

    req.responded_at = timezone.now()
    if not accept:
        req.status = MatchRequest.Status.DECLINED
        req.save(update_fields=["status", "responded_at"])
        notify(
            req.mentee_profile.user,
            Notification.Verb.MENTOR_DECLINED,
            actor=user,
            target_type="match_request",
            target_id=req.pk,
        )
        return req

    req.status = MatchRequest.Status.ACCEPTED
    req.save(update_fields=["status", "responded_at"])
    _create_match(req.mentor_profile_id, req.mentee_profile, accepted_request=req)
    return req


@transaction.atomic
def staff_match(mentor_profile_id: int, mentee_profile_id: int, *, by: Any) -> Match:
    """A coordinator pairs a mentor and a mentee from the admin; both are emailed each other's contact."""
    if not getattr(by, "is_moderator", False):
        raise DomainError("Only coordinators can arrange matches.", code="forbidden", status_code=403)
    mentee = (
        MentorshipProfile.objects.select_for_update(of=("self",))
        .select_related("user")
        .get(pk=mentee_profile_id, role=MentorshipProfile.Role.MENTEE)
    )
    mentor_user_id = (
        MentorshipProfile.objects.filter(pk=mentor_profile_id, role=MentorshipProfile.Role.MENTOR)
        .values_list("user_id", flat=True)
        .first()
    )
    if mentor_user_id is None:
        raise DomainError("Choose a mentor profile.", code="not_found", status_code=404)
    if mentor_user_id == mentee.user_id:
        raise DomainError("A member can't be matched with themselves.", code="self_match")
    accepted = MatchRequest.objects.filter(
        mentee_profile=mentee, mentor_profile_id=mentor_profile_id, status=MatchRequest.Status.PENDING
    ).first()
    if accepted:
        accepted.status = MatchRequest.Status.ACCEPTED
        accepted.responded_at = timezone.now()
        accepted.save(update_fields=["status", "responded_at"])
    return _create_match(mentor_profile_id, mentee, accepted_request=accepted, arranged_by=by)


def _create_match(
    mentor_profile_id: int,
    mentee: MentorshipProfile,
    *,
    accepted_request: MatchRequest | None = None,
    arranged_by: Any = None,
) -> Match:
    """Shared by mentor acceptance and coordinator matching. Call inside a transaction."""
    # Serialise matches for this mentor so capacity can't be exceeded.
    mentor = MentorshipProfile.objects.select_for_update().get(pk=mentor_profile_id)
    active = Match.objects.filter(mentor_profile=mentor, status=Match.Status.ACTIVE).count()
    if active >= mentor.capacity:
        raise Conflict("This mentor is at capacity. Raise the capacity or end a match first.", code="mentor_full")
    try:
        with transaction.atomic():
            match = Match.objects.create(mentor_profile=mentor, mentee_profile=mentee, arranged_by=arranged_by)
    except IntegrityError as exc:
        # The partial unique index caught a concurrent match by another mentor.
        raise Conflict("This mentee has already been matched with someone else.", code="mentee_taken") from exc

    others = MatchRequest.objects.filter(mentee_profile=mentee, status=MatchRequest.Status.PENDING)
    if accepted_request is not None:
        others = others.exclude(pk=accepted_request.pk)
    others.update(status=MatchRequest.Status.WITHDRAWN, responded_at=timezone.now())
    if active + 1 >= mentor.capacity:
        MentorshipProfile.objects.filter(pk=mentor.pk).update(is_open=False)

    match = Match.objects.select_related("mentor_profile__user", "mentee_profile__user").get(pk=match.pk)
    signals.matched.send(sender=Match, match=match)
    _announce_match(match)
    return match


def _announce_match(match: Match) -> None:
    mentor, mentee = match.mentor_profile, match.mentee_profile
    for me, partner in ((mentor, mentee), (mentee, mentor)):
        notify(me.user, Notification.Verb.MENTOR_ACCEPTED, actor=partner.user, target_type="match", target_id=match.pk)
        lang = me.user.preferred_language
        queue_email(
            "mentorship_matched",
            me.user.email,
            lang,
            {
                "name": me.user.name,
                "partner": partner.user.name,
                "contact_method": partner.get_contact_method_display(),
                "contact_value": partner.contact_value,
                "cta_url": f"{settings.SITE_URL}/{lang}/mentorship/matches",
                "cta_label": "查看结伴" if lang == "zh" else "View match",
            },
        )


def withdraw_request(user: Any, request_id: int) -> None:
    updated = MatchRequest.objects.filter(
        pk=request_id, mentee_profile__user=user, status=MatchRequest.Status.PENDING
    ).update(status=MatchRequest.Status.WITHDRAWN, responded_at=timezone.now())
    if not updated:
        raise DomainError("No open request to withdraw.", code="not_found", status_code=404)


def _match_for_participant(user: Any, match_id: int) -> Match:
    match = (
        Match.objects.select_for_update()
        .select_related("mentor_profile__user", "mentee_profile__user")
        .get(pk=match_id)
    )
    if user.pk not in (match.mentor_profile.user_id, match.mentee_profile.user_id):
        raise DomainError("Not your match.", code="forbidden", status_code=403)
    if match.status != Match.Status.ACTIVE:
        raise Conflict("This match has already ended.", code="match_closed")
    return match


@transaction.atomic
def end_match(user: Any, match_id: int, reason: str = "") -> Match:
    match = _match_for_participant(user, match_id)
    match.status = Match.Status.ENDED
    match.ended_at = timezone.now()
    match.end_reason = reason[:300]
    match.save(update_fields=["status", "ended_at", "end_reason"])
    MentorshipProfile.objects.filter(pk=match.mentor_profile_id).update(is_open=True)
    return match


@transaction.atomic
def confirm_completion(user: Any, match_id: int) -> Match:
    """Both sides confirm after the minimum duration; then the match completes and earns points."""
    match = _match_for_participant(user, match_id)
    days = (timezone.now() - match.started_at).days
    if days < settings.MENTORSHIP_COMPLETION_DAYS:
        raise DomainError(
            f"Matches can be completed after {settings.MENTORSHIP_COMPLETION_DAYS} days.",
            code="too_early",
            extra={"days_remaining": settings.MENTORSHIP_COMPLETION_DAYS - days},
        )
    if user.pk == match.mentor_profile.user_id:
        match.mentor_confirmed = True
    else:
        match.mentee_confirmed = True
    if match.mentor_confirmed and match.mentee_confirmed:
        match.status = Match.Status.COMPLETED
        match.ended_at = timezone.now()
    match.save(update_fields=["mentor_confirmed", "mentee_confirmed", "status", "ended_at"])
    if match.status == Match.Status.COMPLETED:
        MentorshipProfile.objects.filter(pk=match.mentor_profile_id).update(is_open=True)
        signals.match_completed.send(sender=Match, match=match)
    return match
