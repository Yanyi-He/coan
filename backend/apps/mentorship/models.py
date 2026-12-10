from __future__ import annotations

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from apps.core.fields import EncryptedTextField
from apps.core.models import TimeStampedModel
from apps.core.translation import Translatable

TOPICS = (
    "resume",
    "interview",
    "job_search",
    "networking",
    "career_change",
    "credential_recognition",
    "immigration_pathway",
    "housing",
    "banking_credit",
    "tax",
    "education",
    "school_for_kids",
    "language",
    "driving",
    "healthcare",
    "entrepreneurship",
    "mental_wellbeing",
    "daily_life",
)
TOPIC_CHOICES = [(t, t) for t in TOPICS]


class MentorshipProfile(Translatable, TimeStampedModel):
    # City is a place name, shown through apps.core.places, not translated
    TRANSLATED_FIELDS = ("headline", "occupation", "bio")
    SOURCE_LANGUAGE_FIELD = "text_language"

    class Role(models.TextChoices):
        MENTOR = "mentor"
        MENTEE = "mentee"

    class Education(models.TextChoices):
        HIGH_SCHOOL = "high_school"
        COLLEGE = "college"
        BACHELOR = "bachelor"
        MASTER = "master"
        DOCTORATE = "doctorate"
        OTHER = "other"

    class Status(models.TextChoices):
        CITIZEN = "citizen"
        PERMANENT_RESIDENT = "permanent_resident"
        WORK_PERMIT = "work_permit"
        STUDY_PERMIT = "study_permit"
        VISITOR = "visitor"
        PROTECTED_PERSON = "protected_person"
        OTHER = "other"
        UNDISCLOSED = "undisclosed"

    class Gender(models.TextChoices):
        FEMALE = "female"
        MALE = "male"
        NON_BINARY = "non_binary"
        UNDISCLOSED = "undisclosed"

    class AgeRange(models.TextChoices):
        A18 = "18_24"
        A25 = "25_34"
        A35 = "35_44"
        A45 = "45_54"
        A55 = "55_plus"
        UNDISCLOSED = "undisclosed"

    class ContactMethod(models.TextChoices):
        WECHAT = "wechat"
        WHATSAPP = "whatsapp"
        PHONE = "phone"
        INSTAGRAM = "instagram"
        EMAIL = "email"
        OTHER = "other"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mentorship_profiles")
    role = models.CharField(max_length=8, choices=Role.choices)
    headline = models.CharField(max_length=120)
    education = models.CharField(max_length=16, choices=Education.choices)
    occupation = models.CharField(max_length=100)
    industry = models.CharField(max_length=40)
    immigration_status = models.CharField(max_length=24, choices=Status.choices, default=Status.UNDISCLOSED)
    gender = models.CharField(max_length=12, choices=Gender.choices, default=Gender.UNDISCLOSED)
    age_range = models.CharField(max_length=12, choices=AgeRange.choices, default=AgeRange.UNDISCLOSED)
    city = models.CharField(max_length=80)
    province = models.CharField(max_length=2, blank=True)
    years_in_canada = models.PositiveSmallIntegerField(default=0)
    languages = ArrayField(models.CharField(max_length=12), default=list)
    offers = ArrayField(models.CharField(max_length=32, choices=TOPIC_CHOICES), default=list, blank=True)
    needs = ArrayField(models.CharField(max_length=32, choices=TOPIC_CHOICES), default=list, blank=True)
    bio = models.TextField(max_length=1500)
    # The language the member wrote the profile in (detected); see apps.core.translation
    text_language = models.CharField(max_length=2, default="en")
    contact_method = models.CharField(max_length=12, choices=ContactMethod.choices)
    contact_value = EncryptedTextField()
    capacity = models.PositiveSmallIntegerField(default=2, validators=[MinValueValidator(1), MaxValueValidator(8)])
    is_open = models.BooleanField(default=True)
    # When the member agreed that nickname, avatar, headline, introduction, topics, city and
    # languages are shown in the public directory. Contact details are never public.
    public_consent_at = models.DateTimeField(null=True, blank=True)
    # Sample profiles created by `manage.py seed`. They are listed with a "Sample" badge and
    # can't receive requests, so nobody mistakes them for real members.
    is_sample = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "role"], name="mentorship_one_profile_per_role"),
        ]
        indexes = [models.Index(fields=["role", "is_open"]), models.Index(fields=["role", "public_consent_at"])]

    @property
    def is_public(self) -> bool:
        return self.public_consent_at is not None

    def __str__(self) -> str:
        return f"{self.user} ({self.role})"


class MatchRequest(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "pending"
        ACCEPTED = "accepted"
        DECLINED = "declined"
        WITHDRAWN = "withdrawn"

    mentee_profile = models.ForeignKey(MentorshipProfile, on_delete=models.CASCADE, related_name="sent_requests")
    mentor_profile = models.ForeignKey(MentorshipProfile, on_delete=models.CASCADE, related_name="received_requests")
    message = models.TextField(max_length=1000)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["mentee_profile", "mentor_profile"],
                condition=Q(status="pending"),
                name="mentorship_one_pending_request",
            ),
        ]


class Match(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active"
        COMPLETED = "completed"
        ENDED = "ended"

    mentor_profile = models.ForeignKey(MentorshipProfile, on_delete=models.PROTECT, related_name="mentor_matches")
    mentee_profile = models.ForeignKey(MentorshipProfile, on_delete=models.PROTECT, related_name="mentee_matches")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    mentor_confirmed = models.BooleanField(default=False)
    mentee_confirmed = models.BooleanField(default=False)
    end_reason = models.CharField(max_length=300, blank=True)
    # Set when a coordinator paired the two in the admin rather than through a request.
    arranged_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-started_at"]
        constraints = [
            # A mentee has at most one active mentor; mentors may have several mentees.
            models.UniqueConstraint(
                fields=["mentee_profile"], condition=Q(status="active"), name="mentorship_one_active_mentor_per_mentee"
            ),
        ]
