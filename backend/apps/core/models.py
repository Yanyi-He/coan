from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class DailyCount(models.Model):
    """A counter per day and key with an atomic "take one if below the limit" (apps.core.quota)."""

    day = models.DateField()
    key = models.CharField(max_length=64)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["day", "key"], name="core_daily_count_day_key")]

    def __str__(self) -> str:
        return f"{self.day} {self.key}: {self.count}"


class OutboxMessage(models.Model):
    """A Celery task to publish, written in the same transaction as the change it follows (apps.core.outbox)."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SENT = "sent", "Sent"
        DEAD = "dead", "Gave up"

    task = models.CharField(max_length=100)
    args = models.JSONField(default=list, blank=True)
    kwargs = models.JSONField(default=dict, blank=True)
    queue = models.CharField(max_length=32, blank=True)
    countdown = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    available_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True)
    request_id = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["status", "available_at"], name="outbox_due_idx")]

    def __str__(self) -> str:
        return f"{self.task} #{self.pk} ({self.status})"


class TermTranslation(models.Model):
    """Short third-party terms (job titles) translated once and reused: thousands of postings share
    a few thousand titles. `key` is the casefolded, space-normalised source text."""

    class Kind(models.TextChoices):
        TITLE = "title", "Job title"

    kind = models.CharField(max_length=10, choices=Kind.choices)
    key = models.CharField(max_length=300)
    lang = models.CharField(max_length=2)
    text = models.CharField(max_length=300)
    by = models.CharField(max_length=5, default="mt")  # mt | human; a person's version is never replaced
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["kind", "key", "lang"], name="core_term_kind_key_lang")]

    def __str__(self) -> str:
        return f"{self.key} → {self.text}"

    @staticmethod
    def normalise(text: str) -> str:
        return " ".join((text or "").split()).casefold()[:300]
