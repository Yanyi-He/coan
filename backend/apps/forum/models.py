from __future__ import annotations

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.db.models import Q

from apps.core.fields import I18nField
from apps.core.models import TimeStampedModel
from apps.core.translation import Translatable


class Community(models.Model):
    slug = models.SlugField(max_length=40, unique=True)
    name = I18nField()
    description = I18nField(blank=True)
    rules = I18nField(blank=True)
    color = models.CharField(max_length=7, default="#1C4155")
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_archived = models.BooleanField(default=False)
    moderators = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="moderated_communities")

    class Meta:
        ordering = ["sort_order", "slug"]
        verbose_name_plural = "communities"

    def __str__(self) -> str:
        return self.slug


class ContentStatus(models.TextChoices):
    PUBLISHED = "published"
    REMOVED = "removed"  # by a moderator
    DELETED = "deleted"  # by the author


class Post(Translatable, TimeStampedModel):
    TRANSLATED_FIELDS = ("title", "body", "flair")

    class Kind(models.TextChoices):
        TEXT = "text"
        LINK = "link"
        QUESTION = "question"

    community = models.ForeignKey(Community, on_delete=models.PROTECT, related_name="posts")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="posts")
    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.TEXT)
    title = models.CharField(max_length=200)
    body = models.TextField(max_length=40_000, blank=True)
    url = models.URLField(blank=True)
    flair = models.CharField(max_length=32, blank=True)
    language = models.CharField(max_length=2, default="en")
    status = models.CharField(max_length=16, choices=ContentStatus.choices, default=ContentStatus.PUBLISHED)

    score = models.IntegerField(default=0)
    upvotes = models.PositiveIntegerField(default=0)
    downvotes = models.PositiveIntegerField(default=0)
    comment_count = models.PositiveIntegerField(default=0)
    hot_rank = models.FloatField(default=0, db_index=True)

    is_pinned = models.BooleanField(default=False)
    is_locked = models.BooleanField(default=False)
    accepted_comment = models.ForeignKey("Comment", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    edited_at = models.DateTimeField(null=True, blank=True)
    last_activity_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["community", "status", "-hot_rank"], name="forum_post_comm_hot"),
            models.Index(fields=["status", "-hot_rank"], name="forum_post_hot"),
            models.Index(fields=["status", "-created_at"], name="forum_post_new"),
            GinIndex(fields=["title"], opclasses=["gin_trgm_ops"], name="forum_post_title_trgm"),
            GinIndex(fields=["langs"], name="forum_post_langs"),
        ]

    def __str__(self) -> str:
        return self.title

    @property
    def is_visible(self) -> bool:
        return self.status == ContentStatus.PUBLISHED


class Comment(Translatable, TimeStampedModel):
    TRANSLATED_FIELDS = ("body",)

    MAX_DEPTH = 8

    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="comments")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="children")
    depth = models.PositiveSmallIntegerField(default=0)
    body = models.TextField(max_length=10_000)
    language = models.CharField(max_length=2, default="en")
    status = models.CharField(max_length=16, choices=ContentStatus.choices, default=ContentStatus.PUBLISHED)
    score = models.IntegerField(default=0)
    upvotes = models.PositiveIntegerField(default=0)
    downvotes = models.PositiveIntegerField(default=0)
    edited_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["post", "created_at"])]


class Vote(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="votes")
    post = models.ForeignKey(Post, null=True, blank=True, on_delete=models.CASCADE, related_name="votes")
    comment = models.ForeignKey(Comment, null=True, blank=True, on_delete=models.CASCADE, related_name="votes")
    value = models.SmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(value__in=[-1, 1]), name="forum_vote_value"),
            models.CheckConstraint(
                condition=(Q(post__isnull=False, comment__isnull=True) | Q(post__isnull=True, comment__isnull=False)),
                name="forum_vote_one_target",
            ),
            models.UniqueConstraint(
                fields=["user", "post"], condition=Q(post__isnull=False), name="forum_vote_unique_post"
            ),
            models.UniqueConstraint(
                fields=["user", "comment"], condition=Q(comment__isnull=False), name="forum_vote_unique_comment"
            ),
        ]


class SavedPost(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_posts")
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="saves")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "post"], name="forum_saved_unique")]


class Report(models.Model):
    class Reason(models.TextChoices):
        SPAM = "spam"
        HARASSMENT = "harassment"
        MISINFORMATION = "misinformation"
        PRIVACY = "privacy"
        OFF_TOPIC = "off_topic"
        OTHER = "other"

    class Status(models.TextChoices):
        OPEN = "open"
        ACTIONED = "actioned"
        DISMISSED = "dismissed"

    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reports")
    post = models.ForeignKey(Post, null=True, blank=True, on_delete=models.CASCADE, related_name="reports")
    comment = models.ForeignKey(Comment, null=True, blank=True, on_delete=models.CASCADE, related_name="reports")
    reason = models.CharField(max_length=20, choices=Reason.choices)
    detail = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["reporter", "post"], condition=Q(post__isnull=False), name="forum_report_once_post"
            ),
            models.UniqueConstraint(
                fields=["reporter", "comment"], condition=Q(comment__isnull=False), name="forum_report_once_comment"
            ),
        ]
