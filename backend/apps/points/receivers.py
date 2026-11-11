"""Subscribes the points ledger to domain events from every other app.

This is the only module that knows *which* events are worth points; the
domain apps simply announce what happened.
"""

from __future__ import annotations

from typing import Any

from django.dispatch import receiver

from apps.accounts import signals as account_signals
from apps.agent import signals as agent_signals
from apps.events import signals as event_signals
from apps.forum import signals as forum_signals
from apps.mentorship import signals as mentorship_signals
from apps.shop import signals as shop_signals

from . import services
from .rules import donation_rule_for


# --- accounts ---------------------------------------------------------------
@receiver(account_signals.user_registered)
def on_user_registered(sender: Any, user: Any, **_: Any) -> None:
    services.ensure_account(user)
    services.award(user, "signup", ref_type="user", ref_id=user.pk)


@receiver(account_signals.email_verified)
def on_email_verified(sender: Any, user: Any, **_: Any) -> None:
    services.award(user, "email_verified", ref_type="user", ref_id=user.pk)
    if user.referred_by_id:
        services.award(user.referred_by, "referral", ref_type="user", ref_id=user.pk)


@receiver(account_signals.profile_updated)
def on_profile_updated(sender: Any, user: Any, **_: Any) -> None:
    from django.utils import timezone

    services.award(user, "profile_updated", ref_type="profile", ref_id=timezone.localdate().isoformat())


@receiver(account_signals.profile_completed)
def on_profile_completed(sender: Any, user: Any, **_: Any) -> None:
    services.award(user, "profile_completed", ref_type="user", ref_id=user.pk)


# --- forum ------------------------------------------------------------------
@receiver(forum_signals.post_created)
def on_post_created(sender: Any, post: Any, **_: Any) -> None:
    services.award(post.author, "post_created", ref_type="post", ref_id=post.pk)


@receiver(forum_signals.comment_created)
def on_comment_created(sender: Any, comment: Any, **_: Any) -> None:
    if comment.author_id != comment.post.author_id:  # replying in your own thread doesn't farm points
        services.award(comment.author, "comment_created", ref_type="comment", ref_id=comment.pk)


@receiver(forum_signals.post_became_popular)
def on_post_popular(sender: Any, post: Any, **_: Any) -> None:
    services.award(post.author, "post_popular", ref_type="post", ref_id=post.pk)


@receiver(forum_signals.answer_accepted)
def on_answer_accepted(sender: Any, post: Any, comment: Any, **_: Any) -> None:
    if comment.author_id != post.author_id:
        services.award(comment.author, "answer_accepted", ref_type="post", ref_id=post.pk)


@receiver(forum_signals.content_removed)
def on_content_removed(sender: Any, kind: str, obj: Any, violation: bool, **_: Any) -> None:
    rule = "post_created" if kind == "post" else "comment_created"
    services.reverse(obj.author, rule, ref_type=kind, ref_id=obj.pk)
    if violation:
        services.award(obj.author, "content_violation", ref_type=kind, ref_id=obj.pk)


@receiver(forum_signals.report_confirmed)
def on_report_confirmed(sender: Any, report: Any, **_: Any) -> None:
    services.award(report.reporter, "report_confirmed", ref_type="report", ref_id=report.pk)


# --- events -----------------------------------------------------------------
@receiver(event_signals.event_proposed)
def on_event_proposed(sender: Any, event: Any, **_: Any) -> None:
    if event.origin == "community":
        services.award(event.organizer, "event_proposed", ref_type="event", ref_id=event.pk)


@receiver(event_signals.event_approved)
def on_event_approved(sender: Any, event: Any, **_: Any) -> None:
    if event.organizer_id and not event.organizer.is_staff:
        services.award(event.organizer, "event_approved", ref_type="event", ref_id=event.pk)


@receiver(event_signals.event_removed)
def on_event_removed(sender: Any, event: Any, **_: Any) -> None:
    if event.organizer_id:
        services.reverse(event.organizer, "event_proposed", ref_type="event", ref_id=event.pk)


@receiver(event_signals.attendee_checked_in)
def on_checked_in(sender: Any, registration: Any, **_: Any) -> None:
    services.award(registration.user, "event_attended", ref_type="event", ref_id=registration.event_id)


@receiver(event_signals.event_hosted)
def on_event_hosted(sender: Any, event: Any, **_: Any) -> None:
    if event.organizer_id and not event.organizer.is_staff:
        services.award(event.organizer, "event_hosted", ref_type="event", ref_id=event.pk)


# --- mentorship -------------------------------------------------------------
@receiver(mentorship_signals.profile_registered)
def on_mentorship_profile(sender: Any, profile: Any, **_: Any) -> None:
    rule = "mentor_registered" if profile.role == "mentor" else "mentee_registered"
    services.award(profile.user, rule, ref_type="mentorship_profile", ref_id=profile.pk)


@receiver(mentorship_signals.matched)
def on_matched(sender: Any, match: Any, **_: Any) -> None:
    for user in (match.mentor_profile.user, match.mentee_profile.user):
        services.award(user, "mentorship_matched", ref_type="match", ref_id=match.pk)


@receiver(mentorship_signals.match_completed)
def on_match_completed(sender: Any, match: Any, **_: Any) -> None:
    services.award(match.mentor_profile.user, "mentorship_completed_mentor", ref_type="match", ref_id=match.pk)
    services.award(match.mentee_profile.user, "mentorship_completed_mentee", ref_type="match", ref_id=match.pk)


# --- shop -------------------------------------------------------------------
@receiver(shop_signals.donation_accepted)
def on_donation_accepted(sender: Any, donation: Any, **_: Any) -> None:
    txn = services.award(
        donation.donor, donation_rule_for(donation.value_band), ref_type="donation", ref_id=donation.pk
    )
    if txn:
        type(donation).objects.filter(pk=donation.pk).update(points_awarded=txn.delta)


# --- agent ------------------------------------------------------------------
@receiver(agent_signals.feedback_given)
def on_agent_feedback(sender: Any, feedback: Any, **_: Any) -> None:
    services.award(feedback.user, "agent_feedback", ref_type="agent_turn", ref_id=feedback.turn_id)
