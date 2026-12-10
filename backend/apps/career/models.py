"""Résumé reviews (docs/AGENT-PLATFORM.md §7). One row per run of the review panel.

Privacy: the uploaded file lives in private storage only until the run reads it, then it is deleted.
What stays is the parsed résumé with the header (name, contact, address) replaced by placeholders, the
job text the member supplied, and the panel's output. Everything is deleted after RETENTION_DAYS, or
at once when the member deletes the review.
"""

from __future__ import annotations

import os
import uuid
from typing import Any

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.volunteers.resume import private_storage


def upload_to(instance: Any, filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    return f"career/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{ext}"


class ResumeReview(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        AWAITING_USER = "awaiting_user", "Waiting for the member"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    ACTIVE = (Status.QUEUED, Status.RUNNING)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="resume_reviews")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.QUEUED)
    lang = models.CharField(max_length=5, default="en")
    job = models.ForeignKey("jobs.JobPosting", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    job_title = models.CharField(max_length=300, blank=True)
    jd_text = models.TextField()
    resume_file = models.FileField(storage=private_storage, upload_to=upload_to, blank=True)
    file_ext = models.CharField(max_length=6)
    inputs = models.JSONField(default=dict, blank=True)
    artifacts = models.JSONField(default=dict, blank=True)
    awaiting = models.JSONField(default=dict, blank=True)
    usage = models.JSONField(default=dict, blank=True)  # staff only; never returned by the API
    is_sample = models.BooleanField(default=False, help_text="Produced without a language model (offline fixtures).")
    error_code = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()
    # Durable execution (docs/adr/0005-durable-runs.md). `attempt` is the fencing token: every claim by a
    # worker increments it, and every write a worker makes is conditional on the value it claimed, so a
    # worker that lost its lease can no longer change the run. The claimant beats `heartbeat_at` every
    # HEARTBEAT seconds; the reconciler resumes or fails runs whose heartbeat went silent.
    attempt = models.PositiveIntegerField(default=0)
    recoveries = models.PositiveSmallIntegerField(default=0)
    queued_at = models.DateTimeField(null=True, blank=True)
    claimed_at = models.DateTimeField(null=True, blank=True)
    heartbeat_at = models.DateTimeField(null=True, blank=True)
    worker = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "-created_at"], name="review_user_idx"),
            models.Index(fields=["status", "started_at"], name="review_status_idx"),
            models.Index(fields=["status", "heartbeat_at"], name="review_heartbeat_idx"),
            models.Index(fields=["expires_at"], name="review_expiry_idx"),
        ]

    def __str__(self) -> str:
        return f"Review {self.id} ({self.status})"


class ReviewEvent(models.Model):
    review = models.ForeignKey(ResumeReview, on_delete=models.CASCADE, related_name="events")
    seq = models.PositiveIntegerField()
    type = models.CharField(max_length=40)
    payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["seq"]
        constraints = [models.UniqueConstraint(fields=["review", "seq"], name="uniq_review_event_seq")]

    def __str__(self) -> str:
        return f"{self.review_id}#{self.seq} {self.type}"
