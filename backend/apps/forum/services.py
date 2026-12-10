from __future__ import annotations

from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from apps.core.exceptions import Conflict, DomainError
from apps.core.permissions import is_moderator
from apps.core.text import detect_lang
from apps.core.translate import request_translation
from apps.notifications.models import Notification
from apps.notifications.services import notify

from . import ranking, signals
from .models import Comment, Community, ContentStatus, Post, Report, SavedPost, Vote

POPULAR_THRESHOLD = 10


def _ensure_can_write(user: Any) -> None:
    if not user.is_active:
        raise DomainError("Your account is not active.", code="inactive", status_code=403)


@transaction.atomic
def create_post(
    author: Any, *, community: Community, title: str, body: str = "", kind: str = "text", url: str = "", flair: str = ""
) -> Post:
    _ensure_can_write(author)
    if community.is_archived:
        raise DomainError("This community is archived.", code="community_archived")
    if kind == Post.Kind.LINK and not url:
        raise DomainError("Link posts need a URL.", code="url_required")
    language = detect_lang(f"{title} {body}")
    post = Post.objects.create(
        community=community,
        author=author,
        kind=kind,
        title=title.strip(),
        body=body.strip(),
        url=url,
        flair=flair,
        language=language,
        langs=[language],
    )
    post.hot_rank = ranking.hot(0, post.created_at.timestamp())
    post.save(update_fields=["hot_rank"])
    request_translation(post)
    signals.post_created.send(sender=Post, post=post)
    return post


@transaction.atomic
def edit_post(
    post: Post, user: Any, *, title: str | None = None, body: str | None = None, flair: str | None = None
) -> Post:
    if post.author_id != user.pk and not is_moderator(user):
        raise DomainError("You can only edit your own posts.", code="forbidden", status_code=403)
    fields = []
    for name, value in (("title", title), ("body", body), ("flair", flair)):
        if value is not None and getattr(post, name) != value:
            setattr(post, name, value.strip())
            fields.append(name)
    if fields:
        post.edited_at = timezone.now()
        post.language = detect_lang(f"{post.title} {post.body}")
        post.refresh_langs()  # translations of the old text no longer count
        post.save(update_fields=[*fields, "edited_at", "language", "langs", "updated_at"])
        request_translation(post)
    return post


@transaction.atomic
def delete_own_post(post: Post, user: Any) -> None:
    if post.author_id != user.pk:
        raise DomainError("You can only delete your own posts.", code="forbidden", status_code=403)
    Post.objects.filter(pk=post.pk).update(status=ContentStatus.DELETED)
    signals.content_removed.send(sender=Post, kind="post", obj=post, violation=False)


@transaction.atomic
def create_comment(author: Any, *, post: Post, body: str, parent: Comment | None = None) -> Comment:
    _ensure_can_write(author)
    post = Post.objects.select_for_update().get(pk=post.pk)
    if not post.is_visible:
        raise DomainError("This post is no longer available.", code="post_unavailable", status_code=404)
    if post.is_locked:
        raise DomainError("This thread is locked.", code="post_locked", status_code=403)
    depth = 0
    if parent is not None:
        if parent.post_id != post.pk:
            raise DomainError("Parent comment belongs to another post.", code="invalid_parent")
        depth = min(parent.depth + 1, Comment.MAX_DEPTH)
        if parent.depth >= Comment.MAX_DEPTH:
            parent = parent.parent  # flatten very deep threads instead of rejecting
    language = detect_lang(body)
    comment = Comment.objects.create(
        post=post, author=author, parent=parent, depth=depth, body=body.strip(), language=language, langs=[language]
    )
    Post.objects.filter(pk=post.pk).update(comment_count=F("comment_count") + 1, last_activity_at=timezone.now())
    request_translation(comment)
    signals.comment_created.send(sender=Comment, comment=comment)

    data = {"post_id": post.pk, "post_title": post.title, "excerpt": comment.body[:140]}
    if parent is not None:
        notify(
            parent.author,
            Notification.Verb.REPLY_TO_COMMENT,
            actor=author,
            target_type="comment",
            target_id=comment.pk,
            data=data,
        )
    if parent is None or parent.author_id != post.author_id:
        notify(
            post.author,
            Notification.Verb.COMMENT_ON_POST,
            actor=author,
            target_type="comment",
            target_id=comment.pk,
            data=data,
        )
    return comment


@transaction.atomic
def edit_comment(comment: Comment, user: Any, *, body: str) -> Comment:
    if comment.author_id != user.pk:
        raise DomainError("You can only edit your own comments.", code="forbidden", status_code=403)
    comment.body = body.strip()
    comment.edited_at = timezone.now()
    comment.language = detect_lang(comment.body)  # an edit may switch language
    comment.refresh_langs()
    comment.save(update_fields=["body", "edited_at", "language", "langs", "updated_at"])
    request_translation(comment)
    return comment


@transaction.atomic
def delete_own_comment(comment: Comment, user: Any) -> None:
    if comment.author_id != user.pk:
        raise DomainError("You can only delete your own comments.", code="forbidden", status_code=403)
    Comment.objects.filter(pk=comment.pk).update(status=ContentStatus.DELETED)
    signals.content_removed.send(sender=Comment, kind="comment", obj=comment, violation=False)


def vote(user: Any, *, value: int, post: Post | None = None, comment: Comment | None = None) -> dict[str, int]:
    """Set the user's vote to -1, 0 (clear) or +1 and update counters atomically."""
    if value not in (-1, 0, 1):
        raise DomainError("Vote must be -1, 0 or 1.", code="invalid_vote")
    target = post or comment
    if target is None:
        raise ValueError("post or comment is required")
    if target.author_id == user.pk:
        raise DomainError("You can't vote on your own content.", code="self_vote")
    model = Post if post is not None else Comment
    lookup = {"post": target} if post is not None else {"comment": target}

    try:
        with transaction.atomic():
            existing = Vote.objects.select_for_update().filter(user=user, **lookup).first()
            old = existing.value if existing else 0
            if old != value:
                if value == 0:
                    existing.delete()  # type: ignore[union-attr]
                elif existing:
                    existing.value = value
                    existing.save(update_fields=["value"])
                else:
                    Vote.objects.create(user=user, value=value, **lookup)
                model.objects.filter(pk=target.pk).update(
                    score=F("score") + (value - old),
                    upvotes=F("upvotes") + (int(value == 1) - int(old == 1)),
                    downvotes=F("downvotes") + (int(value == -1) - int(old == -1)),
                )
            target.refresh_from_db(fields=["score", "upvotes", "downvotes"])
            if post is not None and old != value:
                Post.objects.filter(pk=post.pk).update(hot_rank=ranking.hot(post.score, post.created_at.timestamp()))
                if post.score >= POPULAR_THRESHOLD:
                    signals.post_became_popular.send(sender=Post, post=post)
    except IntegrityError as exc:
        raise Conflict("Your vote is already being recorded.", code="vote_in_progress") from exc
    return {"score": target.score, "upvotes": target.upvotes, "downvotes": target.downvotes, "my_vote": value}


def toggle_save(user: Any, post: Post) -> bool:
    deleted, _ = SavedPost.objects.filter(user=user, post=post).delete()
    if deleted:
        return False
    try:
        SavedPost.objects.create(user=user, post=post)
    except IntegrityError:
        pass
    return True


@transaction.atomic
def accept_answer(user: Any, post: Post, comment: Comment) -> Post:
    if post.author_id != user.pk:
        raise DomainError("Only the author can mark a solution.", code="forbidden", status_code=403)
    if comment.post_id != post.pk or comment.status != ContentStatus.PUBLISHED:
        raise DomainError("Choose a reply from this thread.", code="invalid_comment")
    post.accepted_comment = comment
    post.save(update_fields=["accepted_comment", "updated_at"])
    signals.answer_accepted.send(sender=Post, post=post, comment=comment)
    notify(
        comment.author,
        Notification.Verb.ANSWER_ACCEPTED,
        actor=user,
        target_type="post",
        target_id=post.pk,
        data={"post_id": post.pk, "post_title": post.title},
    )
    return post


def report(
    user: Any, *, reason: str, detail: str = "", post: Post | None = None, comment: Comment | None = None
) -> Report:
    try:
        return Report.objects.create(reporter=user, reason=reason, detail=detail, post=post, comment=comment)
    except IntegrityError as exc:
        raise Conflict("You've already reported this.", code="already_reported") from exc


@transaction.atomic
def moderate_remove(
    moderator: Any, *, post: Post | None = None, comment: Comment | None = None, violation: bool = True
) -> None:
    if not is_moderator(moderator):
        raise DomainError("Moderators only.", code="forbidden", status_code=403)
    target = post or comment
    kind = "post" if post is not None else "comment"
    type(target).objects.filter(pk=target.pk).update(status=ContentStatus.REMOVED)
    signals.content_removed.send(sender=type(target), kind=kind, obj=target, violation=violation)


@transaction.atomic
def resolve_report(moderator: Any, report_obj: Report, *, action: str) -> Report:
    if not is_moderator(moderator):
        raise DomainError("Moderators only.", code="forbidden", status_code=403)
    report_obj = Report.objects.select_for_update().get(pk=report_obj.pk)
    if report_obj.status != Report.Status.OPEN:
        return report_obj
    if action == "remove":
        moderate_remove(moderator, post=report_obj.post, comment=report_obj.comment, violation=True)
        report_obj.status = Report.Status.ACTIONED
        signals.report_confirmed.send(sender=Report, report=report_obj)
    else:
        report_obj.status = Report.Status.DISMISSED
    report_obj.resolved_by = moderator
    report_obj.resolved_at = timezone.now()
    report_obj.save(update_fields=["status", "resolved_by", "resolved_at"])
    return report_obj


def set_flags(moderator: Any, post: Post, *, pinned: bool | None = None, locked: bool | None = None) -> Post:
    if not is_moderator(moderator):
        raise DomainError("Moderators only.", code="forbidden", status_code=403)
    if pinned is not None:
        post.is_pinned = pinned
    if locked is not None:
        post.is_locked = locked
    post.save(update_fields=["is_pinned", "is_locked", "updated_at"])
    return post
