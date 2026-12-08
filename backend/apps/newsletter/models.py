"""Monthly newsletter: double opt-in subscribers with a consent record, and issues sent in batches."""

from __future__ import annotations

import secrets

from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


def new_token() -> str:
    return secrets.token_urlsafe(24)


class Subscriber(TimeStampedModel):
    """One address. Consent is kept as shown (CASL record keeping): wording, where, when, confirmed when."""

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for confirmation"
        CONFIRMED = "confirmed", "Subscribed"
        UNSUBSCRIBED = "unsubscribed", "Unsubscribed"

    email = models.EmailField(unique=True)
    # Random, so links in emails never contain the address. The unsubscribe link is this token;
    # the confirmation link is this token signed with a timestamp.
    token = models.CharField(max_length=40, unique=True, default=new_token, editable=False)
    lang = models.CharField(max_length=2, default="zh")
    status = models.CharField(max_length=14, choices=Status.choices, default=Status.PENDING, db_index=True)
    consent_text = models.TextField(help_text="The consent wording the person agreed to, as shown.")
    consent_source = models.CharField(max_length=40, default="footer")
    consented_at = models.DateTimeField()
    confirm_sent_at = models.DateTimeField(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    unsubscribed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.email} ({self.get_status_display()})"


class Issue(TimeStampedModel):
    """One newsletter, written in both languages; each subscriber gets their own language."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SENDING = "sending", "Sending"
        SENT = "sent", "Sent"

    subject_zh = models.CharField(max_length=150)
    subject_en = models.CharField(max_length=150)
    body_zh = models.TextField(help_text="Plain text. Blank lines separate paragraphs.")
    body_en = models.TextField(help_text="Plain text. Blank lines separate paragraphs.")
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.DRAFT, db_index=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    queued_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.subject_en or self.subject_zh


class Delivery(TimeStampedModel):
    """One issue to one subscriber. Rows are created when the issue is queued, then sent in batches."""

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        SENT = "sent", "Sent"
        SKIPPED = "skipped", "Skipped (unsubscribed before sending)"
        FAILED = "failed", "Failed"

    issue = models.ForeignKey(Issue, on_delete=models.CASCADE, related_name="deliveries")
    subscriber = models.ForeignKey(Subscriber, on_delete=models.CASCADE, related_name="deliveries")
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.QUEUED, db_index=True)
    sent_at = models.DateTimeField(null=True, blank=True, db_index=True)
    error = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["issue", "subscriber"], name="newsletter_one_delivery_per_issue")
        ]
