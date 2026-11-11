from __future__ import annotations

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models.functions import Lower

from apps.core.models import TimeStampedModel


class Role(models.TextChoices):
    """The open volunteer roles (copy for each lives in the frontend message catalogs)."""

    VISUAL_DESIGNER = "visual_designer", "Visual Designer"
    TRANSLATOR = "translator", "Content Translator"
    VIDEO_PRODUCER = "video_producer", "Video Editor / Producer"
    PLATFORM_OPERATOR = "platform_operator", "Social Media / Platform Operator"
    WEB_DEVELOPER = "web_developer", "Web Designer / Web Developer"


class VolunteerApplication(TimeStampedModel):
    class Languages(models.TextChoices):
        ZH = "zh", "Chinese"
        EN = "en", "English"
        BOTH = "both", "Chinese and English"

    class Availability(models.TextChoices):
        LIGHT = "lt3", "Under 3 hours a week"
        REGULAR = "3to6", "3 to 6 hours a week"
        HIGH = "gt6", "More than 6 hours a week"

    class Status(models.TextChoices):
        NEW = "new", "New"
        CONTACTED = "contacted", "Contacted"
        ONBOARDED = "onboarded", "Onboarded"
        DECLINED = "declined", "Declined"
        WITHDRAWN = "withdrawn", "Withdrawn"

    OPEN_STATUSES = (Status.NEW, Status.CONTACTED)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="volunteer_applications",
    )
    name = models.CharField(max_length=80)
    email = models.EmailField()
    roles = ArrayField(models.CharField(max_length=32, choices=Role.choices), size=len(Role.choices))
    languages = models.CharField(max_length=4, choices=Languages.choices)
    availability = models.CharField(max_length=4, choices=Availability.choices)
    city = models.CharField(max_length=80, blank=True)
    portfolio_url = models.URLField(blank=True)
    message = models.TextField(max_length=2000)
    lang = models.CharField(max_length=2, default="zh", help_text="Language for our replies")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NEW, db_index=True)
    notes = models.TextField(blank=True, help_text="Internal notes from the Volunteer Management Department")

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # One open application per address; a declined or withdrawn applicant may apply again.
            models.UniqueConstraint(
                Lower("email"),
                condition=models.Q(status__in=["new", "contacted"]),
                name="volunteers_one_open_application_per_email",
            ),
            models.CheckConstraint(condition=models.Q(roles__len__gt=0), name="volunteers_at_least_one_role"),
        ]

    def __str__(self) -> str:
        return f"{self.name} <{self.email}> ({', '.join(self.roles)})"
