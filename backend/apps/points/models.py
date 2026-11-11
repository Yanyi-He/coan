from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.fields import I18nField

from .rules import level_for, next_level_threshold


class PointAccount(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="point_account",
        primary_key=True,
    )
    balance = models.IntegerField(default=0)
    lifetime_earned = models.IntegerField(default=0)
    checkin_streak = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(balance__gte=0), name="points_balance_non_negative"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id}: {self.balance}"

    @property
    def level(self) -> str:
        return level_for(self.lifetime_earned)

    @property
    def next_level_at(self) -> int | None:
        return next_level_threshold(self.lifetime_earned)


class PointRule(models.Model):
    """Admin-editable overrides of the default rule catalogue."""

    code = models.SlugField(max_length=48, unique=True)
    amount = models.IntegerField()
    daily_cap = models.PositiveIntegerField(null=True, blank=True)
    lifetime_cap = models.PositiveIntegerField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    title = I18nField()

    class Meta:
        ordering = ["code"]

    def __str__(self) -> str:
        return f"{self.code} ({self.amount:+d})"


class PointTransaction(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="point_transactions")
    rule_code = models.SlugField(max_length=48, db_index=True)
    delta = models.IntegerField()
    balance_after = models.IntegerField()
    ref_type = models.CharField(max_length=32, blank=True)
    ref_id = models.CharField(max_length=64, blank=True)
    idempotency_key = models.CharField(max_length=160)
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "idempotency_key"], name="points_txn_idempotent"),
        ]
        indexes = [models.Index(fields=["user", "rule_code", "created_at"])]

    def __str__(self) -> str:
        return f"{self.user_id} {self.rule_code} {self.delta:+d}"


class CheckIn(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="checkins")
    date = models.DateField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "date"], name="points_one_checkin_per_day")]
