from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower

from apps.core.models import TimeStampedModel


class DailyExpression(TimeStampedModel):
    """An everyday English expression with its meaning and a sourced note on where it comes from."""

    class Category(models.TextChoices):
        IDIOM = "idiom", "Idiom"
        SLANG = "slang", "Slang"
        WORKPLACE = "workplace", "Workplace"
        CANADIANISM = "canadianism", "Canadian English"
        CULTURE = "culture", "Culture"

    class Register(models.TextChoices):
        CASUAL = "casual", "Casual"
        NEUTRAL = "neutral", "Neutral"
        FORMAL = "formal", "Formal"
        COARSE = "coarse", "Coarse"

    class Certainty(models.TextChoices):
        ATTESTED = "attested", "Attested"
        PROBABLE = "probable", "Probable"
        DISPUTED = "disputed", "Disputed"

    phrase = models.CharField(max_length=120)
    category = models.CharField(max_length=20, choices=Category.choices)
    register = models.CharField(max_length=10, choices=Register.choices, default=Register.NEUTRAL)
    meaning_en = models.CharField(max_length=300)
    meaning_zh = models.CharField(max_length=300)
    example_en = models.CharField(max_length=400)
    example_zh = models.CharField(max_length=400)
    origin_en = models.TextField()
    origin_zh = models.TextField()
    origin_source_name = models.CharField(max_length=80)
    origin_source_url = models.URLField(max_length=400)
    origin_certainty = models.CharField(max_length=10, choices=Certainty.choices)
    reviewed = models.BooleanField(default=False, help_text="Only reviewed expressions are shown on the site.")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["phrase"]
        constraints = [models.UniqueConstraint(Lower("phrase"), name="uniq_expression_phrase")]

    def __str__(self) -> str:
        return self.phrase


class ReadingSource(TimeStampedModel):
    """A feed the weekly reading is chosen from, with the licence that lets COAN use it."""

    class Mode(models.TextChoices):
        FULL_TEXT = "full_text", "Full text with translation"
        GUIDED = "guided", "Guided pick (headline and link only)"

    key = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=120)
    feed_url = models.URLField(max_length=400)
    mode = models.CharField(max_length=10, choices=Mode.choices)
    license = models.CharField(max_length=80)
    license_url = models.URLField(max_length=400, blank=True)
    attribution = models.CharField(max_length=300, blank=True, help_text="How the source asks to be credited.")
    is_active = models.BooleanField(default=True)
    verified_at = models.DateField(null=True, blank=True)

    def __str__(self) -> str:
        return self.name


class WeeklyRead(TimeStampedModel):
    """One week's reading, annotated for English learners. Week = the Monday it starts."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        REJECTED = "rejected", "Rejected"

    week = models.DateField()
    mode = models.CharField(max_length=10, choices=ReadingSource.Mode.choices)
    source = models.ForeignKey(ReadingSource, null=True, on_delete=models.SET_NULL, related_name="reads")
    title = models.CharField(max_length=300)
    author = models.CharField(max_length=200, blank=True)
    url = models.URLField(max_length=600)
    published_at = models.DateTimeField(null=True, blank=True)
    license = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    source_text = models.TextField(blank=True, help_text="Paragraphs as fetched; the payload is checked against this.")
    payload = models.JSONField(default=dict, blank=True)
    checks = models.JSONField(default=dict, blank=True, help_text="Problems found by the last verification.")
    model = models.CharField(max_length=120, blank=True)
    prompt_version = models.CharField(max_length=20, blank=True)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    published_on = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-week", "mode"]
        constraints = [models.UniqueConstraint(fields=["week", "mode"], name="uniq_weekly_read")]

    def __str__(self) -> str:
        return f"{self.week} · {self.title}"


class SpeakingWeek(models.Model):
    """Slots for practising with a local partner in one week (Monday date)."""

    week = models.DateField(unique=True)
    capacity = models.PositiveSmallIntegerField()
    taken = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-week"]
        constraints = [models.CheckConstraint(condition=Q(taken__lte=F("capacity")), name="speaking_not_oversold")]

    def __str__(self) -> str:
        return f"{self.week} ({self.taken}/{self.capacity})"

    @property
    def remaining(self) -> int:
        return max(0, self.capacity - self.taken)


class SpeakingRequest(TimeStampedModel):
    class Level(models.TextChoices):
        BEGINNER = "beginner", "Beginner"
        INTERMEDIATE = "intermediate", "Intermediate"
        ADVANCED = "advanced", "Advanced"

    class Status(models.TextChoices):
        REQUESTED = "requested", "Waiting for a partner"
        MATCHED = "matched", "Partner assigned"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        EXPIRED = "expired", "Expired"

    ACTIVE = (Status.REQUESTED, Status.MATCHED, Status.COMPLETED)

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="speaking_requests")
    week = models.ForeignKey(SpeakingWeek, on_delete=models.PROTECT, related_name="requests")
    topic = models.CharField(max_length=200)
    level = models.CharField(max_length=12, choices=Level.choices)
    availability = models.CharField(max_length=300)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.REQUESTED)
    partner_name = models.CharField(max_length=120, blank=True)
    partner_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="speaking_partnered"
    )
    scheduled_for = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True, help_text="Internal; never shown to the member.")
    points_txn = models.ForeignKey("points.PointTransaction", null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "week"],
                condition=Q(status__in=["requested", "matched", "completed"]),
                name="one_speaking_request_per_week",
            )
        ]


class CoachSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    scenario = models.CharField(max_length=16)
    lang = models.CharField(max_length=2)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    # Six ordered events, each with transcript, structured feedback and usage.
    turns = models.JSONField(default=list)
    lease = models.UUIDField(null=True)
    busy_until = models.DateTimeField(null=True)


class WordProgress(models.Model):
    CURRENT_DECK = "sde"
    deck = models.CharField(max_length=16, default=CURRENT_DECK)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    word = models.CharField(max_length=40)
    card = models.JSONField(default=dict)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "deck", "word"], name="unique_member_deck_word")]


class WordReview(models.Model):
    progress = models.ForeignKey(WordProgress, related_name="reviews", on_delete=models.CASCADE)
    event_id = models.UUIDField()
    at = models.DateTimeField()
    mode = models.CharField(max_length=10)
    rating = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["progress", "event_id"], name="unique_word_event")]
