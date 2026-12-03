"""Desired-state interactions. Counters and source rows commit together."""

from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.core.exceptions import Conflict, DomainError
from apps.core.permissions import is_moderator

from .events import TOPIC_LIFECYCLE, emit
from .models import CounterShard, CreatorFollow, Video, VideoComment, VideoLike, VideoReport, VideoState


def public_video(video_id):
    return get_object_or_404(Video, pk=video_id, state=VideoState.PUBLISHED)


def counter_delta(video_id, user_id, field, delta):
    shard, _ = CounterShard.objects.get_or_create(video_id=video_id, shard=user_id % 16)
    CounterShard.objects.filter(pk=shard.pk).update(**{field: F(field) + delta})


@transaction.atomic
def set_like(user, video_id, liked):
    video = public_video(video_id)
    if liked:
        _, created = VideoLike.objects.get_or_create(video=video, user=user)
        if created:
            counter_delta(video.id, user.pk, "likes", 1)
    else:
        deleted, _ = VideoLike.objects.filter(video=video, user=user).delete()
        if deleted:
            counter_delta(video.id, user.pk, "likes", -1)


@transaction.atomic
def set_follow(user, creator_id, followed):
    from django.contrib.auth import get_user_model

    creator = get_object_or_404(get_user_model(), pk=creator_id, is_active=True)
    if creator.pk == user.pk:
        raise DomainError("You cannot follow yourself.", code="cannot_follow_self")
    if followed:
        CreatorFollow.objects.get_or_create(user=user, creator=creator)
    else:
        CreatorFollow.objects.filter(user=user, creator=creator).delete()


@transaction.atomic
def add_comment(user, video_id, key, body):
    video = public_video(video_id)
    comment, created = VideoComment.objects.get_or_create(
        author=user, idempotency_key=key, defaults={"video": video, "body": body}
    )
    if comment.video_id != video.id or comment.body != body:
        raise Conflict("This idempotency key was already used.", code="idempotency_conflict")
    if created:
        counter_delta(video.id, user.pk, "comments", 1)
    return comment


@transaction.atomic
def remove_comment(user, comment_id):
    comment = get_object_or_404(VideoComment.objects.select_for_update(), pk=comment_id)
    if comment.author_id != user.pk and not is_moderator(user):
        raise DomainError("You cannot remove this comment.", status_code=403, code="permission_denied")
    if comment.removed_at:
        return
    comment.removed_at = timezone.now()
    comment.save(update_fields=["removed_at"])
    counter_delta(comment.video_id, comment.author_id, "comments", -1)


def report_video(user, video_id, reason):
    video = public_video(video_id)
    VideoReport.objects.get_or_create(video=video, reporter=user, defaults={"reason": reason})


@transaction.atomic
def transition_video(user, video_id, action, note=""):
    video = get_object_or_404(Video.objects.select_for_update(), pk=video_id)
    moderator = is_moderator(user)
    if video.creator_id != user.pk and not moderator:
        raise DomainError("You cannot change this video.", status_code=403, code="permission_denied")
    if action == "submit":
        if video.state == VideoState.PENDING_REVIEW:
            return video
        if video.state not in {VideoState.READY, VideoState.REJECTED}:
            raise Conflict("Finish processing before submitting for review.", code="invalid_video_state")
        video.state = VideoState.PENDING_REVIEW
        video.review_note = ""
    elif action in {"approve", "reject", "remove"}:
        if not moderator:
            raise DomainError("A moderator must review this video.", status_code=403, code="permission_denied")
        if action == "approve" and video.state == VideoState.PUBLISHED:
            return video
        if action != "remove" and video.state != VideoState.PENDING_REVIEW:
            raise Conflict("This video is not awaiting review.", code="invalid_video_state")
        if action == "approve":
            video.state = VideoState.PUBLISHED
            video.published_at = timezone.now()
        else:
            video.state = VideoState.REJECTED if action == "reject" else VideoState.WITHDRAWN
        video.reviewed_by = user
        video.review_note = note
    elif action == "withdraw":
        if video.state == VideoState.WITHDRAWN:
            return video
        video.state = VideoState.WITHDRAWN
    else:
        raise DomainError("Unknown action.", code="invalid_action")
    video.save()
    emit(
        TOPIC_LIFECYCLE,
        video.id,
        f"video.{action}",
        {"video_id": str(video.id), "actor_id": user.pk, "state": video.state},
    )
    return video
