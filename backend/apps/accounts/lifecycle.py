"""Downloading your data and closing your account (docs/DESIGN.md §12, PIPEDA principles 9 and 5).

`export_account` gathers everything the site holds about a member into one JSON document.
`delete_account` closes the account in one transaction:

- deleted: mentorship contact details and introductions, assistant conversations, résumé reviews and
  their files, notifications, saved posts, blocks, private messages the member sent, volunteer and
  contact forms they filled in, their newsletter subscription and their profile photo;
- withdrawn: open orders (points refunded), future event registrations (seats released), speaking
  requests still waiting for a partner (points refunded), active mentorship matches (ended), pending
  mentorship requests;
- blanked but kept: forum posts and comments become "deleted" with their text removed, so threads
  stay readable; shipping details on past orders and notes on past registrations are cleared;
- kept: the points ledger, past orders and donation records, tied to the anonymised account row so
  the ledger invariant (balance == sum of deltas) still holds.

The account row itself stays as `deleted-<id>` with every personal field emptied, a placeholder email
and an unusable password. Its email and username become free for a new registration.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.core.exceptions import DomainError

logger = logging.getLogger(__name__)

EXPORT_VERSION = 1


def _iso(value: Any) -> Any:
    return value.isoformat() if isinstance(value, datetime) else value


def _rows(qs: Any, *fields: str) -> list[dict[str, Any]]:
    return [{k: _iso(v) for k, v in row.items()} for row in qs.values(*fields)]


def export_account(user: Any) -> dict[str, Any]:
    """Everything stored about `user`, as plain JSON-ready data. Other members' personal data is left out."""
    from apps.agent.models import AgentSession
    from apps.career.models import AttestedFact, ResumeReview
    from apps.contact.models import ContactMessage
    from apps.events.models import Event, Registration
    from apps.forum.models import Comment, Post, SavedPost
    from apps.language.models import CoachSession, SpeakingRequest, WordProgress
    from apps.mentorship.models import MentorshipProfile
    from apps.messaging.models import Message
    from apps.newsletter.models import Subscriber
    from apps.notifications.models import Notification
    from apps.points.models import PointAccount, PointTransaction
    from apps.shop.models import Donation, Redemption
    from apps.volunteers.models import VolunteerApplication

    account = PointAccount.objects.filter(user=user).first()
    sessions = AgentSession.objects.filter(user=user).prefetch_related("turns").order_by("created_at")
    return {
        "format": "coan-account-export",
        "version": EXPORT_VERSION,
        "exported_at": timezone.now().isoformat(),
        "account": {
            "username": user.username,
            "email": user.email,
            "display_name": user.display_name,
            "name_latin": user.name_latin,
            "bio": user.bio,
            "city": user.city,
            "province": user.province,
            "arrived_year": user.arrived_year,
            "preferred_language": user.preferred_language,
            "avatar": user.avatar.name if user.avatar else None,
            "avatar_preset": user.avatar_preset,
            "date_joined": _iso(user.date_joined),
            "last_login": _iso(user.last_login),
            "email_verified_at": _iso(user.email_verified_at),
            "marketing_opt_in": user.marketing_opt_in,
            "referral_code": user.referral_code,
        },
        "points": {
            "balance": account.balance if account else 0,
            "lifetime_earned": account.lifetime_earned if account else 0,
            "transactions": _rows(
                PointTransaction.objects.filter(user=user).order_by("created_at"),
                "rule_code",
                "delta",
                "balance_after",
                "note",
                "created_at",
            ),
        },
        "orders": _rows(
            Redemption.objects.filter(user=user).order_by("created_at"),
            "product__slug",
            "quantity",
            "points_spent",
            "status",
            "shipping",
            "note",
            "created_at",
            "fulfilled_at",
        ),
        "donations": _rows(
            Donation.objects.filter(donor=user).order_by("created_at"),
            "title",
            "description",
            "category",
            "condition",
            "value_band",
            "handover",
            "pickup_area",
            "status",
            "points_awarded",
            "created_at",
        ),
        "forum": {
            "posts": _rows(
                Post.objects.filter(author=user).order_by("created_at"),
                "id",
                "community__slug",
                "kind",
                "title",
                "body",
                "url",
                "flair",
                "language",
                "status",
                "created_at",
            ),
            "comments": _rows(
                Comment.objects.filter(author=user).order_by("created_at"),
                "id",
                "post_id",
                "parent_id",
                "body",
                "language",
                "status",
                "created_at",
            ),
            "saved_posts": list(SavedPost.objects.filter(user=user).values_list("post_id", flat=True)),
        },
        "messages_sent": _rows(
            Message.objects.filter(sender=user).order_by("created_at"), "conversation_id", "body", "created_at"
        ),
        "events": {
            "registrations": _rows(
                Registration.objects.filter(user=user).order_by("created_at"),
                "event__slug",
                "status",
                "note",
                "created_at",
                "checked_in_at",
                "cancelled_at",
            ),
            "organised": list(Event.objects.filter(organizer=user).values_list("slug", flat=True)),
        },
        "mentorship_profiles": _rows(
            MentorshipProfile.objects.filter(user=user),
            "role",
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
            "public_consent_at",
            "created_at",
        ),
        "coach_sessions": [
            {"scenario": s.scenario, "language": s.lang, "created_at": _iso(s.created_at), "turns": s.turns}
            for s in CoachSession.objects.filter(user=user, created_at__gt=timezone.now() - timedelta(days=30))
        ],
        "word_progress": [
            {
                "deck": p.deck,
                "word": p.word,
                "card": p.card,
                "reviews": [{"at": _iso(r.at), "mode": r.mode, "rating": r.rating} for r in p.reviews.all()],
            }
            for p in WordProgress.objects.filter(user=user).prefetch_related("reviews")
        ],
        "speaking_requests": _rows(
            SpeakingRequest.objects.filter(user=user).order_by("created_at"),
            "topic",
            "level",
            "availability",
            "status",
            "scheduled_for",
            "created_at",
        ),
        "assistant_conversations": [
            {
                "title": s.title,
                "lang": s.lang,
                "created_at": _iso(s.created_at),
                "turns": [
                    {"question": t.query, "answer": t.answer, "rating": t.rating, "created_at": _iso(t.created_at)}
                    for t in s.turns.all()
                ],
            }
            for s in sessions
        ],
        "resume_reviews": _rows(
            ResumeReview.objects.filter(user=user).order_by("created_at"),
            "status",
            "lang",
            "job_title",
            "jd_text",
            "inputs",
            "artifacts",
            "contacts",
            "allow_improvement",
            "rating",
            "comment",
            "created_at",
            "finished_at",
        ),
        "career_facts": _rows(
            AttestedFact.objects.filter(user=user).order_by("created_at"),
            "kind",
            "keyword",
            "question",
            "about",
            "text",
            "source",
            "created_at",
        ),
        "notifications": _rows(
            Notification.objects.filter(recipient=user).order_by("created_at"),
            "verb",
            "target_type",
            "target_id",
            "read_at",
            "created_at",
        ),
        "volunteer_applications": _rows(
            VolunteerApplication.objects.filter(_yours(user)).order_by("created_at"),
            "name",
            "email",
            "roles",
            "languages",
            "availability",
            "phone",
            "city",
            "portfolio_url",
            "resume_name",
            "status",
            "created_at",
        ),
        "contact_messages": _rows(
            ContactMessage.objects.filter(_yours(user)).order_by("created_at"),
            "name",
            "email",
            "topic",
            "message",
            "status",
            "created_at",
        ),
        "newsletter": _rows(
            Subscriber.objects.filter(email__iexact=user.email),
            "email",
            "lang",
            "status",
            "consented_at",
            "confirmed_at",
            "unsubscribed_at",
        ),
    }


def _yours(user: Any) -> Q:
    """Forms are linked to the account when sent signed in, and by email when sent signed out."""
    return Q(user=user) | Q(email__iexact=user.email)


def delete_account(user: Any, *, password: str) -> None:
    from apps.agent.models import AgentFeedback, AgentSession
    from apps.career.models import AttestedFact, ResumeReview
    from apps.contact.models import ContactMessage
    from apps.core.models import DailyCount
    from apps.events import services as events
    from apps.events.models import Registration
    from apps.forum.models import Comment, ContentStatus, Post, SavedPost
    from apps.language import services as language
    from apps.language.models import CoachSession, SpeakingRequest, WordProgress
    from apps.mentorship.models import Match, MatchRequest, MentorshipProfile
    from apps.messaging.models import Block, Message
    from apps.newsletter.models import Subscriber
    from apps.notifications.models import Notification
    from apps.shop import services as shop
    from apps.shop.models import Donation, Redemption
    from apps.volunteers.models import VolunteerApplication

    if not user.check_password(password):
        raise DomainError("That password is incorrect.", code="wrong_password")
    if user.is_staff or user.is_superuser:
        raise DomainError("Staff accounts are closed by an administrator.", code="staff_account", status_code=403)

    files: list[Any] = []
    now = timezone.now()
    with transaction.atomic():
        user = get_user_model().objects.select_for_update().get(pk=user.pk)

        DailyCount.objects.filter(key=f"coach.{user.pk}").delete()
        CoachSession.objects.filter(user=user).delete()
        WordProgress.objects.filter(user=user).delete()
        # Withdraw what is still in progress, through the same services members use
        for order in Redemption.objects.select_for_update().filter(user=user, status__in=shop.OPEN_STATUSES):
            shop._cancel_and_refund(order, note=f"Order R{order.pk:06d} cancelled: account closed")
        for reg in Registration.objects.filter(
            user=user, status__in=Registration.ACTIVE, event__starts_at__gt=now
        ).select_related("event"):
            events.cancel_registration(user, reg.event)
        for req in SpeakingRequest.objects.select_for_update().filter(
            user=user, status=SpeakingRequest.Status.REQUESTED
        ):
            language._release(req, SpeakingRequest.Status.CANCELLED)

        # Mentorship: contact details go at once. Profiles referenced by a match stay as empty shells
        # (Match protects them); the others are deleted.
        profiles = MentorshipProfile.objects.filter(user=user)
        Match.objects.filter(
            Q(mentor_profile__in=profiles) | Q(mentee_profile__in=profiles), status=Match.Status.ACTIVE
        ).update(status=Match.Status.ENDED, ended_at=now, end_reason="account_closed")
        MatchRequest.objects.filter(
            Q(mentor_profile__in=profiles) | Q(mentee_profile__in=profiles), status=MatchRequest.Status.PENDING
        ).update(status=MatchRequest.Status.WITHDRAWN, responded_at=now)
        matched = set(
            Match.objects.filter(Q(mentor_profile__in=profiles) | Q(mentee_profile__in=profiles)).values_list(
                "mentor_profile_id", "mentee_profile_id"
            )
        )
        keep = {pk for pair in matched for pk in pair}
        profiles.filter(pk__in=keep).update(
            headline="",
            occupation="",
            city="",
            province="",
            bio="",
            offers=[],
            needs=[],
            languages=[],
            contact_method="",
            contact_value="",
            is_open=False,
            public_consent_at=None,
            translations={},
        )
        profiles.exclude(pk__in=keep).delete()

        # Forum: threads stay readable, the member's words do not
        Post.objects.filter(author=user).update(
            status=ContentStatus.DELETED, title="", body="", url="", flair="", translations={}
        )
        Comment.objects.filter(author=user).update(status=ContentStatus.DELETED, body="", translations={})
        SavedPost.objects.filter(user=user).delete()

        Message.objects.filter(sender=user).delete()
        Block.objects.filter(Q(blocker=user) | Q(blocked=user)).delete()
        Notification.objects.filter(recipient=user).delete()
        AgentFeedback.objects.filter(user=user).delete()
        AgentSession.objects.filter(user=user).delete()

        for review in ResumeReview.objects.filter(user=user):
            if review.resume_file:
                files.append(review.resume_file)
        ResumeReview.objects.filter(user=user).delete()
        AttestedFact.objects.filter(user=user).delete()
        for application in VolunteerApplication.objects.filter(_yours(user)):
            if application.resume:
                files.append(application.resume)
        VolunteerApplication.objects.filter(_yours(user)).delete()
        ContactMessage.objects.filter(_yours(user)).delete()
        Subscriber.objects.filter(email__iexact=user.email).delete()

        # Records the points ledger depends on: kept, without personal details
        Redemption.objects.filter(user=user).update(shipping={}, note="")
        Donation.objects.filter(donor=user).update(description="", pickup_area="")
        Registration.objects.filter(user=user).update(note="")
        SpeakingRequest.objects.filter(user=user).update(topic="", availability="", notes="")

        if user.avatar:
            files.append(user.avatar)
        _anonymise(user, now)
        _revoke_tokens(user)

    # Files go only after the rows are gone for good
    def remove_files() -> None:
        for f in files:
            try:
                f.storage.delete(f.name)
            except Exception:  # a missing file must not undo a closed account
                logger.warning("accounts.delete_file_failed", extra={"name": f.name})

    transaction.on_commit(remove_files)
    logger.info("accounts.closed", extra={"user_id": user.pk})


def _anonymise(user: Any, now: datetime) -> None:
    user.username = f"deleted-{user.pk}"
    user.email = f"deleted-{user.pk}@deleted.invalid"
    for field in ("first_name", "last_name", "display_name", "name_latin", "bio", "city", "province", "avatar_preset"):
        setattr(user, field, "")
    user.avatar = None
    user.arrived_year = None
    user.referred_by = None
    user.marketing_opt_in = False
    user.email_verified_at = None
    user.translations = {}
    user.is_active = False
    user.deleted_at = now
    user.set_unusable_password()
    user.save()


def _revoke_tokens(user: Any) -> None:
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)
