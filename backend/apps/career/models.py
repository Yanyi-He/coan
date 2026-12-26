"""Résumé reviews (docs/AGENT-PLATFORM.md §7). One row per run: the review panel, then, if the member asks
for it, the tailored version.

Privacy: the uploaded file lives in private storage only until the run reads it, then it is deleted.
What stays is the parsed résumé with the header (name, contact, address) replaced by placeholders, the
job text the member supplied, and the panel's output. The contact details are kept apart from it, encrypted,
for the export alone; no model call receives them. Exported files are made on request and never stored.
Everything is deleted after RETENTION_DAYS, or at once when the member deletes the review.
"""

from __future__ import annotations

import os
import uuid
from typing import Any

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from apps.core.fields import EncryptedTextField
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

    class Phase(models.TextChoices):
        REVIEW = "review", "Review"
        TAILOR = "tailor", "Tailored version"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="resume_reviews")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.QUEUED)
    # A run that fails while tailoring keeps its finished review: the status goes back to "succeeded" and
    # error_code says what went wrong.
    phase = models.CharField(max_length=8, choices=Phase.choices, default=Phase.REVIEW)
    lang = models.CharField(max_length=5, default="en")
    job = models.ForeignKey("jobs.JobPosting", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    job_title = models.CharField(max_length=300, blank=True)
    jd_text = models.TextField()
    resume_file = models.FileField(storage=private_storage, upload_to=upload_to, blank=True)
    file_ext = models.CharField(max_length=6)
    inputs = models.JSONField(default=dict, blank=True)
    artifacts = models.JSONField(default=dict, blank=True)
    awaiting = models.JSONField(default=dict, blank=True)
    contacts = EncryptedTextField(blank=True, default="", editable=False)  # agent_runtime.career.redact.Vault, as JSON
    usage = models.JSONField(default=dict, blank=True)  # staff only; never returned by the API
    is_sample = models.BooleanField(default=False, help_text="Produced without a language model (offline fixtures).")
    error_code = models.CharField(max_length=40, blank=True)
    # The member's own box to tick, off by default: see ReviewOutcome
    allow_improvement = models.BooleanField(default=False)
    reward = models.JSONField(default=dict, blank=True)  # staff only (agent_runtime/career/reward.py)
    rating = models.PositiveSmallIntegerField(null=True, blank=True)
    comment = models.TextField(blank=True, max_length=1000)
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
    created_at = models.DateTimeField(default=timezone.now)  # when it happened, not when it was written

    class Meta:
        ordering = ["seq"]
        constraints = [models.UniqueConstraint(fields=["review", "seq"], name="uniq_review_event_seq")]

    def __str__(self) -> str:
        return f"{self.review_id}#{self.seq} {self.type}"


class AttestedFact(models.Model):
    """Something a member told us about their own experience, in their own words. With the résumé it is all a
    rewrite may draw on. Kept for later reviews until the member deletes it or closes the account."""

    class Kind(models.TextChoices):
        SKILL = "skill", "Skill"
        METRIC = "metric", "Number or detail"

    class Source(models.TextChoices):
        ANSWER = "answer", "Answer to a question"
        EDIT = "edit", "The member's own edit"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="attested_facts")
    kind = models.CharField(max_length=8, choices=Kind.choices)
    keyword = models.CharField(max_length=120, blank=True)  # skills: the posting's word for it
    about = models.TextField(blank=True, max_length=600)  # numbers: the résumé line they belong to
    question = models.CharField(max_length=300, blank=True)  # what we asked, empty for the member's own edit
    text = models.TextField(blank=True, max_length=600)
    source = models.CharField(max_length=8, choices=Source.choices, default=Source.ANSWER)
    review = models.ForeignKey(ResumeReview, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(
                "user", Lower("keyword"), condition=models.Q(kind="skill"), name="uniq_fact_skill_per_user"
            )
        ]

    def __str__(self) -> str:
        return f"Fact {self.pk} ({self.kind})"


class ReviewOutcome(models.Model):
    """What is kept of an expired review when the member agreed to it: counts and scores, never text, and no
    link to the member. Reviews without that consent leave nothing behind."""

    features = models.JSONField(default=dict)
    config = models.JSONField(default=dict)
    results = models.JSONField(default=dict)
    reward = models.FloatField(null=True, blank=True)
    rating = models.PositiveSmallIntegerField(null=True, blank=True)
    month = models.DateField(help_text="First day of the month of the review; the exact time is not kept.")

    class Meta:
        ordering = ["-month"]

    def __str__(self) -> str:
        return f"Outcome {self.pk} ({self.month:%Y-%m})"
