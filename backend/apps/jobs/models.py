from __future__ import annotations

from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel


class JobSource(TimeStampedModel):
    """One employer board or aggregator feed that the crawler reads."""

    class Kind(models.TextChoices):
        GREENHOUSE = "greenhouse", "Greenhouse"
        LEVER = "lever", "Lever"
        ASHBY = "ashby", "Ashby"
        WORKDAY = "workday", "Workday"
        ADZUNA = "adzuna", "Adzuna"

    key = models.SlugField(max_length=80, unique=True)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    company = models.CharField(max_length=120, help_text="Employer name shown on cards (aggregators: label only).")
    config = models.JSONField(default=dict, blank=True, help_text="Board token, site, tenant… per kind.")
    country = models.CharField(max_length=2, default="CA", help_text="Employer's main market.")
    is_active = models.BooleanField(default=True)
    verified_at = models.DateField(null=True, blank=True, help_text="When the board was last checked by hand.")
    last_run_at = models.DateTimeField(null=True, blank=True)
    last_status = models.CharField(max_length=20, blank=True)
    consecutive_failures = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["company"]

    def __str__(self) -> str:
        return f"{self.company} ({self.get_kind_display()})"

    @property
    def is_aggregator(self) -> bool:
        return self.kind == self.Kind.ADZUNA


class JobPosting(TimeStampedModel):
    class Category(models.TextChoices):
        IT = "it", "IT"
        ENGINEERING = "engineering", "Engineering"
        BUSINESS = "business", "Business & finance"
        ADMIN = "admin", "Administrative"
        OTHER = "other", "Other"

    class CategorySource(models.TextChoices):
        RULE = "rule", "Title rules"
        MODEL = "model", "Language model"
        PENDING = "pending", "Waiting for the model"
        DEFAULT = "default", "Default"
        STAFF = "staff", "Set by staff"

    class Remote(models.TextChoices):
        ONSITE = "onsite", "On site"
        HYBRID = "hybrid", "Hybrid"
        REMOTE = "remote", "Remote"
        UNKNOWN = "unknown", "Unknown"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        EXPIRED = "expired", "Expired"
        HIDDEN = "hidden", "Hidden by staff"

    source = models.ForeignKey(JobSource, on_delete=models.CASCADE, related_name="postings")
    external_id = models.CharField(max_length=200)
    title = models.CharField(max_length=300)
    # The title in Chinese, from the shared term cache (apps.jobs.titles); the Chinese site lists a
    # posting only once it has one.
    title_zh = models.CharField(max_length=300, blank=True)
    company = models.CharField(max_length=200)
    location_raw = models.CharField(max_length=300, blank=True)
    city = models.CharField(max_length=100, blank=True)
    province = models.CharField(max_length=2, blank=True)
    country = models.CharField(max_length=2, blank=True)
    remote = models.CharField(max_length=10, choices=Remote.choices, default=Remote.UNKNOWN)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    category_source = models.CharField(max_length=10, choices=CategorySource.choices, default=CategorySource.DEFAULT)
    employment_type = models.CharField(max_length=60, blank=True)
    posted_at = models.DateTimeField(null=True, blank=True)
    first_seen_at = models.DateTimeField()
    last_seen_at = models.DateTimeField()
    missed_runs = models.PositiveSmallIntegerField(default=0)
    url = models.URLField(max_length=800)
    description_text = models.TextField(blank=True)
    content_hash = models.CharField(max_length=64, db_index=True)
    dedupe_key = models.CharField(max_length=300, db_index=True)
    canonical = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="duplicates",
        help_text="Set when the same job is listed better elsewhere; only canonical rows are shown.",
    )  # fmt: skip
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    is_pinned = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_pinned", "-posted_at"]
        constraints = [models.UniqueConstraint(fields=["source", "external_id"], name="uniq_job_per_source")]
        indexes = [
            models.Index(fields=["status", "category", "-posted_at"], name="job_listing_idx"),
            models.Index(fields=["country", "province", "city"], name="job_place_idx"),
            models.Index(fields=["status"], name="job_visible_idx", condition=Q(canonical__isnull=True)),
            GinIndex(fields=["title"], name="job_title_trgm", opclasses=["gin_trgm_ops"]),
            GinIndex(fields=["company"], name="job_company_trgm", opclasses=["gin_trgm_ops"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} · {self.company}"


class CrawlRun(models.Model):
    class Status(models.TextChoices):
        RUNNING = "running", "Running"
        OK = "ok", "OK"
        ERROR = "error", "Error"
        SKIPPED = "skipped", "Skipped"
        BLOCKED = "blocked", "Blocked by robots.txt"

    source = models.ForeignKey(JobSource, on_delete=models.CASCADE, related_name="runs")
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.RUNNING)
    fetched = models.PositiveIntegerField(default=0)
    kept = models.PositiveIntegerField(default=0, help_text="In Canada or the US.")
    created = models.PositiveIntegerField(default=0)
    updated = models.PositiveIntegerField(default=0)
    expired = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["-started_at"]
