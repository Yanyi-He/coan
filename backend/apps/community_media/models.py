from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import TimeStampedModel


class VideoState(models.TextChoices):
    INITIALIZING = "initializing"
    UPLOADING = "uploading"
    QUEUED = "queued"
    PROCESSING = "processing"
    READY = "ready"
    PENDING_REVIEW = "pending_review"
    PUBLISHED = "published"
    REJECTED = "rejected"
    FAILED = "failed"
    WITHDRAWN = "withdrawn"


class Video(TimeStampedModel):
    class Category(models.TextChoices):
        COMMUNITY = "community", "Community"
        LIFE = "life", "Everyday life"
        LANGUAGE = "language", "Language"
        CAREERS = "careers", "Careers"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="media_videos")
    title = models.CharField(max_length=160)
    description = models.TextField(max_length=2000, blank=True)
    category = models.CharField(max_length=16, choices=Category.choices)
    language = models.CharField(max_length=12, choices=[("en", "English"), ("zh", "中文"), ("bilingual", "Bilingual")])
    state = models.CharField(max_length=20, choices=VideoState.choices, default=VideoState.INITIALIZING)
    generation = models.PositiveIntegerField(default=1)
    source_key = models.CharField(max_length=240, unique=True)
    source_etag = models.CharField(max_length=128, blank=True)
    source_bytes = models.PositiveBigIntegerField()
    duration_ms = models.PositiveIntegerField(default=0)
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    output_prefix = models.CharField(max_length=300, blank=True)
    renditions = models.JSONField(default=list)
    quality = models.JSONField(default=dict)
    published_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="media_reviews"
    )
    review_note = models.CharField(max_length=500, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["-published_at", "-id"], condition=Q(state="published"), name="media_feed_live_idx"),
            models.Index(
                fields=["category", "-published_at", "-id"],
                condition=Q(state="published"),
                name="media_category_live_idx",
            ),
            models.Index(fields=["creator", "-created_at"], name="media_creator_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(source_bytes__gt=0), name="media_source_positive"),
            models.CheckConstraint(
                condition=~Q(state="published") | Q(published_at__isnull=False), name="media_publication_has_date"
            ),
        ]


class UploadSession(TimeStampedModel):
    video = models.OneToOneField(Video, primary_key=True, on_delete=models.CASCADE, related_name="upload")
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    idempotency_key = models.CharField(max_length=80)
    fingerprint = models.CharField(max_length=64)
    upload_id = models.CharField(max_length=1024, blank=True)
    content_type = models.CharField(max_length=64)
    part_size = models.PositiveIntegerField()
    expires_at = models.DateTimeField()
    operation_token = models.UUIDField(null=True)
    operation_expires_at = models.DateTimeField(null=True)
    completed_at = models.DateTimeField(null=True)
    aborted_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["creator", "idempotency_key"], name="media_upload_idempotency")]
        indexes = [models.Index(fields=["expires_at"], name="media_upload_expiry_idx")]


class ProcessingJob(TimeStampedModel):
    class State(models.TextChoices):
        QUEUED = "queued"
        PROCESSING = "processing"
        SUCCEEDED = "succeeded"
        FAILED = "failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    video = models.ForeignKey(Video, on_delete=models.CASCADE, related_name="jobs")
    generation = models.PositiveIntegerField()
    state = models.CharField(max_length=16, choices=State.choices, default=State.QUEUED)
    attempts = models.PositiveIntegerField(default=0)
    lease_version = models.PositiveBigIntegerField(default=0)
    lease_expires_at = models.DateTimeField(null=True)
    available_at = models.DateTimeField(default=timezone.now)
    last_enqueued_at = models.DateTimeField(default=timezone.now)
    error_code = models.CharField(max_length=80, blank=True)
    finished_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["video", "generation"], name="media_job_generation_unique")]
        indexes = [models.Index(fields=["state", "available_at"], name="media_job_schedule_idx")]


class OutboxEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    topic = models.CharField(max_length=80)
    key = models.CharField(max_length=80)
    payload = models.JSONField()
    created_at = models.DateTimeField(default=timezone.now)
    available_at = models.DateTimeField(default=timezone.now)
    claim_token = models.UUIDField(null=True)
    claim_expires_at = models.DateTimeField(null=True)
    attempts = models.PositiveIntegerField(default=0)
    delivered_at = models.DateTimeField(null=True)

    class Meta:
        indexes = [
            models.Index(
                fields=["available_at", "created_at"],
                condition=Q(delivered_at__isnull=True),
                name="media_outbox_pending_idx",
            )
        ]


class VideoLike(models.Model):
    video = models.ForeignKey(Video, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["video", "user"], name="media_like_unique")]


class CounterShard(models.Model):
    video = models.ForeignKey(Video, on_delete=models.CASCADE, related_name="counter_shards")
    shard = models.PositiveSmallIntegerField()
    likes = models.PositiveBigIntegerField(default=0)
    comments = models.PositiveBigIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["video", "shard"], name="media_counter_shard_unique")]


class CreatorFollow(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="media_following")
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="media_followers")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "creator"], name="media_follow_unique"),
            models.CheckConstraint(condition=~Q(user=models.F("creator")), name="media_cannot_follow_self"),
        ]


class VideoComment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    video = models.ForeignKey(Video, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    body = models.CharField(max_length=1200)
    idempotency_key = models.CharField(max_length=80)
    created_at = models.DateTimeField(default=timezone.now)
    removed_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["author", "idempotency_key"], name="media_comment_idempotency")]
        indexes = [models.Index(fields=["video", "created_at", "id"], name="media_comments_cursor_idx")]


class VideoReport(models.Model):
    video = models.ForeignKey(Video, on_delete=models.CASCADE)
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    reason = models.CharField(max_length=500)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["video", "reporter"], name="media_report_unique")]


class PlaybackEvent(models.Model):
    id = models.UUIDField(primary_key=True)
    video = models.ForeignKey(Video, on_delete=models.CASCADE)
    session_id = models.UUIDField()
    kind = models.CharField(max_length=16)
    watched_ms = models.PositiveIntegerField(default=0)
    buffering_ms = models.PositiveIntegerField(default=0)
    occurred_at = models.DateTimeField()
    received_at = models.DateTimeField(default=timezone.now, db_index=True)
    fingerprint = models.CharField(max_length=64)
