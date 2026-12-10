"""Read side: what the public job pages show."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.contrib.postgres.search import TrigramSimilarity
from django.db.models import Count, F, Max, Q, QuerySet
from django.utils import timezone

from .models import CrawlRun, JobPosting

SUMMARY_PER_CATEGORY = 12
# COAN serves newcomers to Canada: lists show Canadian postings unless a country is chosen.
DEFAULT_COUNTRY = "CA"


def visible() -> QuerySet[JobPosting]:
    """Active, canonical postings (duplicates found elsewhere are folded into one)."""
    return JobPosting.objects.filter(status=JobPosting.Status.ACTIVE, canonical__isnull=True).select_related("source")


def ordered(qs: QuerySet[JobPosting]) -> QuerySet[JobPosting]:
    return qs.order_by("-is_pinned", F("posted_at").desc(nulls_last=True), "-id")


def in_language(qs: QuerySet[JobPosting], lang: str) -> QuerySet[JobPosting]:
    """The Chinese site lists a posting once its title has a Chinese version (apps.jobs.titles)."""
    return qs.exclude(title_zh="") if lang == "zh" else qs


def search(params: dict[str, Any], lang: str = "en") -> QuerySet[JobPosting]:
    qs = in_language(visible(), lang)
    if (category := params.get("category")) in JobPosting.Category.values:
        qs = qs.filter(category=category)
    country = (params.get("country") or DEFAULT_COUNTRY).upper()
    if country in {"CA", "US"}:
        qs = qs.filter(country=country)  # "ALL" keeps both
    if province := (params.get("province") or "").upper():
        qs = qs.filter(province=province[:2])
    if city := (params.get("city") or "").strip():
        qs = qs.filter(city__iexact=city[:100])
    if (remote := params.get("remote")) in JobPosting.Remote.values:
        qs = qs.filter(remote=remote)
    if (days := str(params.get("posted_within") or "")).isdigit() and 0 < int(days) <= 90:
        qs = qs.filter(posted_at__gte=timezone.now() - timedelta(days=int(days)))
    if q := (params.get("q") or "").strip()[:100]:
        qs = qs.annotate(sim=TrigramSimilarity("title", q) + TrigramSimilarity("company", q)).filter(
            Q(title__icontains=q) | Q(title_zh__icontains=q) | Q(company__icontains=q) | Q(sim__gt=0.25)
        )
    return ordered(qs)


def last_updated() -> Any:
    return CrawlRun.objects.filter(status=CrawlRun.Status.OK).aggregate(at=Max("finished_at"))["at"]


def summary(lang: str = "en") -> dict[str, Any]:
    """Counts per category and the newest in each (Canadian postings), for the employment page."""
    base = in_language(visible(), lang).filter(country=DEFAULT_COUNTRY)
    counts = dict(base.values_list("category").annotate(n=Count("id")).values_list("category", "n"))
    categories = [
        {
            "key": key,
            "count": counts.get(key, 0),
            "latest": list(ordered(base.filter(category=key))[:SUMMARY_PER_CATEGORY]),
        }
        for key in JobPosting.Category.values
    ]
    return {"updated_at": last_updated(), "total": sum(counts.values()), "categories": categories}
