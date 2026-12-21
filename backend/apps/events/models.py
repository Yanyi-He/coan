from __future__ import annotations

import secrets

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.core.fields import I18nField
from apps.core.models import TimeStampedModel
from apps.core.translation import BilingualText


def _checkin_token() -> str:
    return secrets.token_urlsafe(18)


class Event(BilingualText, TimeStampedModel):
    BILINGUAL_FIELDS = ("title", "summary", "body")

    class Origin(models.TextChoices):
        OFFICIAL = "official"  # organised or endorsed by COAN
        COMMUNITY = "community"  # proposed by a member

    class Status(models.TextChoices):
        PUBLISHED = "published"
        CANCELLED = "cancelled"
        COMPLETED = "completed"
        REMOVED = "removed"

    class Category(models.TextChoices):
        WORKSHOP = "workshop"
        INFO_SESSION = "info_session"
        CAREER = "career"
        NETWORKING = "networking"
        SOCIAL = "social"
        FAMILY = "family"
        WELLNESS = "wellness"
        VOLUNTEERING = "volunteering"

    class Language(models.TextChoices):
        ZH = "zh"
        EN = "en"
        BILINGUAL = "bilingual"

    slug = models.SlugField(max_length=80, unique=True)
    title = I18nField()
    summary = I18nField()
    body = I18nField(blank=True)
    cover = models.ImageField(upload_to="events/", blank=True)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.SOCIAL)
    origin = models.CharField(max_length=12, choices=Origin.choices, default=Origin.COMMUNITY, db_index=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PUBLISHED, db_index=True)
    language = models.CharField(max_length=10, choices=Language.choices, default=Language.BILINGUAL)

    starts_at = models.DateTimeField(db_index=True)
    ends_at = models.DateTimeField()
    venue_name = models.CharField(max_length=120, blank=True)
    address = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=80, blank=True, db_index=True)
    is_online = models.BooleanField(default=False)
    online_url = models.URLField(blank=True)

    capacity = models.PositiveIntegerField(default=30)
    registered_count = models.PositiveIntegerField(default=0)
    waitlist_enabled = models.BooleanField(default=True)
    price_cents = models.PositiveIntegerField(default=0)
    currency = models.CharField(max_length=3, default="CAD")

    organizer = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="organized_events"
    )
    contact_name = models.CharField(max_length=80)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=30, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    reminder_sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["starts_at"]
        constraints = [
            models.CheckConstraint(condition=Q(registered_count__lte=F("capacity")), name="events_no_overbooking"),
            models.CheckConstraint(condition=Q(ends_at__gt=F("starts_at")), name="events_ends_after_start"),
        ]
        indexes = [models.Index(fields=["status", "origin", "starts_at"])]

    def __str__(self) -> str:
        return self.slug

    @classmethod
    def translation_candidates(cls) -> models.QuerySet[Event]:
        return cls.objects.filter(status=cls.Status.PUBLISHED, ends_at__gte=timezone.now())

    @property
    def spots_left(self) -> int:
        return max(self.capacity - self.registered_count, 0)

    @property
    def is_free(self) -> bool:
        return self.price_cents == 0

    @property
    def is_official(self) -> bool:
        return self.origin == self.Origin.OFFICIAL


class Registration(TimeStampedModel):
    class Status(models.TextChoices):
        CONFIRMED = "confirmed"
        WAITLISTED = "waitlisted"
        PENDING_PAYMENT = "pending_payment"
        CANCELLED = "cancelled"

    class Payment(models.TextChoices):
        NOT_REQUIRED = "not_required"
        PENDING = "pending"
        PAID = "paid"
        AT_DOOR = "at_door"
        REFUNDED = "refunded"

    ACTIVE = (Status.CONFIRMED, Status.WAITLISTED, Status.PENDING_PAYMENT)

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="registrations")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="registrations")
    status = models.CharField(max_length=16, choices=Status.choices, db_index=True)
    payment_status = models.CharField(max_length=16, choices=Payment.choices, default=Payment.NOT_REQUIRED)
    payment_ref = models.CharField(max_length=120, blank=True)
    checkin_token = models.CharField(max_length=32, unique=True, default=_checkin_token)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["event", "user"],
                condition=Q(status__in=["confirmed", "waitlisted", "pending_payment"]),
                name="events_one_active_registration",
            ),
        ]
        indexes = [models.Index(fields=["event", "status", "created_at"])]
