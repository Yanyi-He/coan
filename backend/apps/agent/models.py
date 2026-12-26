from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.core.fields import I18nField
from apps.core.models import TimeStampedModel


class KnowledgeDocument(TimeStampedModel):
    """Curated, bilingual settlement guide used for retrieval. Reviewed by staff."""

    class Topic(models.TextChoices):
        IMMIGRATION = "immigration"
        HEALTH = "health"
        BANKING = "banking"
        HOUSING = "housing"
        EMPLOYMENT = "employment"
        TAX = "tax"
        EDUCATION = "education"
        DRIVING = "driving"
        DAILY_LIFE = "daily_life"

    slug = models.SlugField(max_length=80, unique=True)
    topic = models.CharField(max_length=16, choices=Topic.choices)
    title = I18nField()
    body = I18nField()
    source_url = models.URLField(blank=True)
    reviewed_at = models.DateField()
    needs_review = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["topic", "slug"]

    def __str__(self) -> str:
        return self.slug


class AgentSession(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="agent_sessions")
    title = models.CharField(max_length=120, blank=True)
    lang = models.CharField(max_length=2, default="en")

    class Meta:
        ordering = ["-updated_at"]


class AgentTurn(models.Model):
    """One question/answer, logged with everything needed for learning and off-policy evaluation."""

    session = models.ForeignKey(AgentSession, on_delete=models.CASCADE, related_name="turns")
    index = models.PositiveIntegerField()
    query = models.TextField()
    answer = models.TextField(blank=True)

    # Bandit log: context x, action a, propensity p, reward r (+ policy identity for OPE).
    features = models.JSONField(default=list)
    arm = models.CharField(max_length=16, db_index=True)
    propensity = models.FloatField()
    action_probs = models.JSONField(default=dict)
    policy_name = models.CharField(max_length=24)
    policy_version = models.PositiveIntegerField(default=0)

    citations = models.JSONField(default=list)
    steps = models.JSONField(default=list)
    critic = models.JSONField(default=dict)
    revised = models.BooleanField(default=False)
    latency_ms = models.PositiveIntegerField(default=0)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)

    # Reward signals.
    rating = models.SmallIntegerField(null=True, blank=True)
    rephrased = models.BooleanField(default=False)
    citation_clicked = models.BooleanField(default=False)
    continued = models.BooleanField(default=False)
    reward = models.FloatField(null=True, blank=True)
    reward_applied_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["session", "index"]
        constraints = [models.UniqueConstraint(fields=["session", "index"], name="agent_turn_order")]


class AgentFeedback(models.Model):
    class Reason(models.TextChoices):
        WRONG = "wrong"
        OUTDATED = "outdated"
        UNCLEAR = "unclear"
        NOT_RELEVANT = "not_relevant"
        TOO_LONG = "too_long"
        HELPFUL = "helpful"

    turn = models.ForeignKey(AgentTurn, on_delete=models.CASCADE, related_name="feedback")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    rating = models.SmallIntegerField()
    reasons = models.JSONField(default=list, blank=True)
    comment = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["turn", "user"], name="agent_one_feedback_per_turn")]


class BanditState(models.Model):
    policy_name = models.CharField(max_length=24, unique=True)
    state = models.JSONField(default=dict)
    version = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.policy_name} v{self.version}"


class SpendDay(models.Model):
    """Model spend per day and feature (docs/adr/0006-model-gateway.md).

    The row whose feature is "*" carries the site-wide cap: every request first adds an upper bound of its
    cost to `reserved_micros` with a conditional UPDATE, then swaps it for the real cost. One row and one
    statement, so the cap holds across every web and worker process. Amounts are millionths of the
    currency the provider bills in (settings.AGENT["PRICES"]).
    """

    TOTAL = "*"

    day = models.DateField()
    feature = models.CharField(max_length=32)
    reserved_micros = models.BigIntegerField(default=0)
    spent_micros = models.BigIntegerField(default=0)
    requests = models.PositiveIntegerField(default=0)
    input_tokens = models.BigIntegerField(default=0)
    cached_input_tokens = models.BigIntegerField(default=0)
    output_tokens = models.BigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-day", "feature"]
        constraints = [models.UniqueConstraint(fields=["day", "feature"], name="agent_spend_day_feature")]

    def __str__(self) -> str:
        return f"{self.day} {self.feature}: {self.spent_micros / 1e6:.4f}"


class PromoGrant(models.Model):
    """One conservative envelope per OpenAI organization and issued credit expiry."""

    organization = models.CharField(max_length=100)
    expires_at = models.DateTimeField()
    cap_micros = models.PositiveBigIntegerField()
    used_micros = models.PositiveBigIntegerField(default=0)
    enabled = models.BooleanField(default=False)
    stopped = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "expires_at"], name="unique_promo_grant")]
