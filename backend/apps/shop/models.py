from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.fields import I18nField
from apps.core.models import TimeStampedModel
from apps.core.translation import BilingualText


class Product(BilingualText, TimeStampedModel):
    BILINGUAL_FIELDS = ("name", "description")

    class Category(models.TextChoices):
        ESSENTIALS = "essentials"  # transit cards, groceries
        MERCH = "merch"  # COAN goods
        SERVICE = "service"  # résumé review, mock interview, practice partners
        EXPERIENCE = "experience"  # museum passes, workshops
        COMMUNITY_ITEM = "community_item"  # donated by members

    class Fulfillment(models.TextChoices):
        PICKUP = "pickup"
        SHIPPING = "shipping"
        DIGITAL = "digital"
        BOOKING = "booking"

    slug = models.SlugField(max_length=80, unique=True)
    name = I18nField()
    description = I18nField()
    category = models.CharField(max_length=16, choices=Category.choices, db_index=True)
    fulfillment = models.CharField(max_length=10, choices=Fulfillment.choices, default=Fulfillment.PICKUP)
    points_price = models.PositiveIntegerField()
    stock = models.PositiveIntegerField(default=0)
    per_user_limit = models.PositiveSmallIntegerField(null=True, blank=True)
    min_level = models.CharField(max_length=16, blank=True)
    cover = models.ImageField(upload_to="shop/", blank=True)
    gallery = models.JSONField(default=list, blank=True)
    badge = models.CharField(max_length=16, blank=True)
    is_active = models.BooleanField(default=True)
    sort_weight = models.SmallIntegerField(default=0)
    redeemed_count = models.PositiveIntegerField(default=0)
    donated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="donated_products"
    )

    class Meta:
        ordering = ["-sort_weight", "-created_at"]
        constraints = [models.CheckConstraint(condition=Q(points_price__gt=0), name="shop_price_positive")]

    def __str__(self) -> str:
        return self.slug

    @classmethod
    def translation_candidates(cls) -> models.QuerySet[Product]:
        return cls.objects.filter(is_active=True)


class Redemption(TimeStampedModel):
    class Status(models.TextChoices):
        PLACED = "placed"
        READY = "ready"
        FULFILLED = "fulfilled"
        CANCELLED = "cancelled"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="redemptions")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="redemptions")
    quantity = models.PositiveSmallIntegerField(default=1)
    points_spent = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PLACED, db_index=True)
    shipping = models.JSONField(default=dict, blank=True)
    note = models.CharField(max_length=300, blank=True)
    idempotency_key = models.CharField(max_length=64)
    fulfilled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "idempotency_key"], name="shop_redemption_idempotent"),
        ]


class Donation(TimeStampedModel):
    class Category(models.TextChoices):
        CLOTHING = "clothing"
        FURNITURE = "furniture"
        KITCHEN = "kitchen"
        ELECTRONICS = "electronics"
        BOOKS = "books"
        KIDS = "kids"
        SPORTS = "sports"
        OTHER = "other"

    class Condition(models.TextChoices):
        NEW = "new"
        LIKE_NEW = "like_new"
        GOOD = "good"
        FAIR = "fair"

    class ValueBand(models.TextChoices):
        SMALL = "s"
        MEDIUM = "m"
        LARGE = "l"

    class Handover(models.TextChoices):
        DROPOFF = "dropoff"
        PICKUP = "pickup"

    class Status(models.TextChoices):
        SUBMITTED = "submitted"
        ACCEPTED = "accepted"
        RECEIVED = "received"
        REJECTED = "rejected"

    donor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="donations")
    title = models.CharField(max_length=120)
    description = models.TextField(max_length=1500)
    category = models.CharField(max_length=12, choices=Category.choices)
    condition = models.CharField(max_length=10, choices=Condition.choices)
    value_band = models.CharField(max_length=1, choices=ValueBand.choices, default=ValueBand.SMALL)
    handover = models.CharField(max_length=8, choices=Handover.choices, default=Handover.DROPOFF)
    pickup_area = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SUBMITTED, db_index=True)
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=300, blank=True)
    points_awarded = models.PositiveIntegerField(default=0)
    listed_product = models.OneToOneField(
        Product, null=True, blank=True, on_delete=models.SET_NULL, related_name="source_donation"
    )

    class Meta:
        ordering = ["-created_at"]


class DonationPhoto(models.Model):
    donation = models.ForeignKey(Donation, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to="donations/")
