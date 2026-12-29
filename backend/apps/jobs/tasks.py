from __future__ import annotations

from datetime import datetime, timedelta

from celery import shared_task
from django.conf import settings
from django.db import connection
from django.utils import timezone

from . import services
from .models import CrawlRun, JobSource

# "JOBS" namespaces PostgreSQL's two-integer advisory locks.
CRAWL_LOCK_NAMESPACE = 0x4A4F4253

# Workday tenants share data centres and rate limits (see adapters.base.SHARED_HOSTS).
WORKDAY_STAGGER = 120


def crawl_window(now: datetime) -> datetime | None:
    """Most recent scheduled boundary in Toronto, including across DST and missed ticks."""
    cadence = settings.JOBS_CRAWL_SCHEDULE
    if cadence == "off":
        return None
    local = timezone.localtime(now, timezone.get_default_timezone()) - timedelta(minutes=20)
    if cadence == "weekly":
        local -= timedelta(days=local.weekday())
    hour = local.hour // 6 * 6 if cadence == "six_hourly" else 0
    return local.replace(hour=hour, minute=20, second=0, microsecond=0)


def is_due(source: JobSource, now: datetime) -> bool:
    window = crawl_window(now)
    if window is None:
        return False
    if not source.last_run_at:
        return True
    if services.inside_minimum_interval(source, now):
        return False
    if source.last_run_at < window:
        return True
    if source.last_status != CrawlRun.Status.ERROR or now - source.last_run_at < timedelta(hours=2):
        return False
    # One catch-up for a lost network connection. Do not repeat rate-limited or metered calls.
    if source.is_aggregator:
        return False
    runs = source.runs.filter(finished_at__gte=window).order_by("-finished_at").values_list("error", flat=True)
    attempts = list(runs[:2])
    return len(attempts) == 1 and attempts[0].startswith(services.NETWORK_ERROR)


@shared_task(name="jobs.crawl_all", time_limit=60)
def crawl_all(*, scheduled: bool = False) -> int:
    """Fan out one crawl per due source. Manual requests ignore the calendar."""
    sources = JobSource.objects.filter(is_active=True).order_by("pk")
    now = timezone.now()
    workday = count = 0
    for source in sources:
        if scheduled and not is_due(source, now):
            continue
        pk, kind = source.pk, source.kind
        delay = 0
        if kind == JobSource.Kind.WORKDAY:
            delay = workday * WORKDAY_STAGGER
            workday += 1
        if scheduled:
            crawl_source.apply_async((pk,), kwargs={"scheduled": True}, countdown=delay, expires=delay + 900)
        elif kind == JobSource.Kind.WORKDAY:
            crawl_source.apply_async((pk,), countdown=delay)
        else:
            crawl_source.delay(pk)
        count += 1
    return count


@shared_task(name="jobs.crawl_source", soft_time_limit=270, time_limit=300, acks_late=True)
def crawl_source(source_id: int, *, scheduled: bool = False) -> str:
    # A Mac may sleep longer than a Redis lock TTL. Keep the lock for the worker's DB
    # session, without keeping a transaction open while fetching a board.
    with connection.cursor() as cursor:
        key = (CRAWL_LOCK_NAMESPACE, source_id)
        cursor.execute("SELECT pg_try_advisory_lock(%s, %s)", key)
        if not cursor.fetchone()[0]:
            return "busy"
        try:
            source = JobSource.objects.filter(pk=source_id, is_active=True).first()
            if source is None:
                return "inactive"
            if scheduled and not is_due(source, timezone.now()):
                return "not_due"
            run = services.crawl_source(source)
        finally:
            cursor.execute("SELECT pg_advisory_unlock(%s, %s)", key)
    if run.status == "ok" and settings.JOBS_MODEL_ENRICHMENT:
        classify_pending.delay()
        translate_titles.apply_async(countdown=120)
    return run.status


@shared_task(name="jobs.classify_pending", soft_time_limit=270, time_limit=300)
def classify_pending() -> int:
    return services.classify_pending() if settings.JOBS_MODEL_ENRICHMENT else 0


@shared_task(name="jobs.translate_titles", soft_time_limit=540, time_limit=600)
def translate_titles(limit: int = 500) -> dict[str, int]:
    from .titles import fill_titles

    return fill_titles(limit) if settings.JOBS_MODEL_ENRICHMENT else {}
