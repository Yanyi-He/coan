from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class ContactMessage(TimeStampedModel):
    """A message sent through the public contact form. Read and answered by staff in the admin."""

    class Topic(models.TextChoices):
        GENERAL = "general", "General question"
        EMPLOYMENT = "employment", "Employment help"
        LANGUAGE = "language", "Language learning"
        VOLUNTEER = "volunteer", "Volunteering"
        PARTNERSHIP = "partnership", "Partnership"
        MEDIA = "media", "Media"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        NEW = "new", "New"
        REPLIED = "replied", "Replied"
        CLOSED = "closed", "Closed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="contact_messages"
    )
    name = models.CharField(max_length=80)
    email = models.EmailField()
    topic = models.CharField(max_length=20, choices=Topic.choices, default=Topic.GENERAL)
    message = models.TextField(max_length=4000)
    lang = models.CharField(max_length=2, default="zh")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NEW, db_index=True)
    notes = models.TextField(blank=True, help_text="Internal notes; never shown to the sender.")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.name} · {self.get_topic_display()}"
