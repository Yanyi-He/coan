"""Crawling: fetch one source, upsert its postings, expire what disappeared, mark duplicates."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Any

import httpx
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.notifications.models import Notification
from apps.notifications.services import notify

from . import normalize
from .adapters import ADAPTERS, PoliteClient, RawJob, SourceBlocked, SourceSkipped, SourceSpec
from .adapters.base import RobotsUnavailable
from .models import CrawlRun, JobPosting, JobSource

log = logging.getLogger(__name__)

SUMMARY_CACHE_KEY = "jobs:summary:v2"
NETWORK_ERROR = "network: "
EXPIRE_AFTER_MISSED = 3
BREAKER_AFTER_FAILURES = 5
# Lower is better: an employer's own board beats an aggregator's copy of the same job
SOURCE_PRIORITY = {"greenhouse": 0, "lever": 0, "ashby": 0, "workday": 0, "adzuna": 2}


def allowed_countries(source: JobSource) -> set[str]:
    return {c.upper() for c in source.config.get("countries", ["CA", "US"])}


def _spec(source: JobSource) -> SourceSpec:
    return SourceSpec(key=source.key, kind=source.kind, company=source.company, config=source.config)


def summary_cache_key(lang: str) -> str:
    return f"{SUMMARY_CACHE_KEY}:{lang}"


def invalidate_summary() -> None:
    cache.delete_many([summary_cache_key(lang) for lang in ("en", "zh")])


def inside_minimum_interval(source: JobSource, now: datetime) -> bool:
    """A failed page can still consume the feed's request quota."""
    if not source.last_run_at or source.last_status not in (CrawlRun.Status.OK, CrawlRun.Status.ERROR):
        return False
    hours = float(source.config.get("min_hours_between_runs") or 0)
    return hours > 0 and now - source.last_run_at < timedelta(hours=hours)


def crawl_source(source: JobSource, *, client: PoliteClient | None = None) -> CrawlRun:
    """Fetch and store one source. Never raises for a source problem: the run records it."""
    run = CrawlRun.objects.create(source=source)
    if inside_minimum_interval(source, timezone.now()):
        min_hours = float(source.config["min_hours_between_runs"])
        # Recorded on the run only: the source keeps the time of its last real run.
        run.status, run.error, run.finished_at = (
            CrawlRun.Status.SKIPPED,
            f"ran less than {min_hours:g} h ago",
            timezone.now(),
        )
        run.save()
        return run
    adapter = ADAPTERS[source.kind]
    own_client = client is None
    client = client or PoliteClient(min_interval=float(source.config.get("min_interval", 1.0)))
    try:
        raws = adapter.fetch(client, _spec(source))
        if raws and not any(raw.external_id and raw.title and raw.url for raw in raws):
            raise ValueError("Job board returned no usable posting identifiers, titles or links")
    except SourceSkipped as exc:
        return _finish(run, source, CrawlRun.Status.SKIPPED, str(exc))
    except SourceBlocked as exc:
        source.is_active = False
        source.save(update_fields=["is_active", "updated_at"])
        _notify_staff(source, f"Turned off: {exc}")
        return _finish(run, source, CrawlRun.Status.BLOCKED, str(exc))
    except Exception as exc:  # network, HTTP or parsing problems are recorded, not raised
        # Offline laptops and robots.txt outages should not disable all employers.
        status = getattr(getattr(exc, "response", None), "status_code", None)
        cause = exc.__cause__ if isinstance(exc, RobotsUnavailable) else exc
        if isinstance(cause, httpx.TransportError):
            return _finish(run, source, CrawlRun.Status.ERROR, NETWORK_ERROR + type(cause).__name__)
        if status == 429 or isinstance(exc, RobotsUnavailable):
            reason = "HTTP 429" if status == 429 else str(exc)
            return _finish(run, source, CrawlRun.Status.ERROR, reason)
        # Adzuna sends credentials in query parameters. Never persist its exception URL.
        if source.is_aggregator:
            exc = RuntimeError(f"{type(exc).__name__} (HTTP {status})" if status else type(exc).__name__)
        log.warning("jobs.crawl_failed", extra={"source": source.key, "error": repr(exc)})
        return _fail(run, source, exc)
    finally:
        if own_client:
            client.close()

    from .titles import apply_cached_titles

    run.fetched = len(raws)
    # Invalidate only once the summary's timestamp, titles and postings are committed together.
    try:
        with transaction.atomic():
            store_postings(source, raws, run)
            apply_cached_titles(source.pk)
            source.consecutive_failures = 0
            return _finish(run, source, CrawlRun.Status.OK, "")
    except Exception as exc:
        # Rolled-back writes must not appear in the counts or leave a permanently running task.
        run.kept = run.created = run.updated = run.expired = 0
        reason = f"storage: {type(exc).__name__}"
        log.error("jobs.store_failed", extra={"source": source.key, "error": reason})
        return _finish(run, source, CrawlRun.Status.ERROR, reason)


@transaction.atomic
def store_postings(source: JobSource, raws: Iterable[RawJob], run: CrawlRun) -> None:
    now = timezone.now()
    countries = allowed_countries(source)
    existing = {p.external_id: p for p in JobPosting.objects.select_for_update().filter(source=source)}
    seen: set[str] = set()
    touched_keys: set[str] = set()
    for raw in raws:
        if not raw.external_id or not raw.title or not raw.url or raw.external_id in seen:
            continue
        loc = normalize.parse_location(raw.location_raw, raw.remote_hint)
        if loc.country not in countries:
            continue
        seen.add(raw.external_id)
        run.kept += 1
        description = normalize.html_to_text(raw.description_html)
        digest = normalize.content_hash(raw.title, raw.company, raw.location_raw, description, raw.url)
        key = normalize.dedupe_key(raw.company, raw.title, loc.city)
        posting = existing.get(raw.external_id)
        if posting is not None and posting.content_hash == digest:
            changed = posting.status == JobPosting.Status.EXPIRED or posting.missed_runs
            posting.last_seen_at, posting.missed_runs = now, 0
            if posting.status == JobPosting.Status.EXPIRED:
                posting.status = JobPosting.Status.ACTIVE
            posting.save(update_fields=["last_seen_at", "missed_runs", "status", "updated_at"])
            if changed:
                touched_keys.add(posting.dedupe_key)
            continue

        fields: dict[str, Any] = {
            "title": raw.title[:300],
            "company": raw.company[:200],
            "location_raw": raw.location_raw[:300],
            "city": loc.city[:100],
            "province": loc.province,
            "country": loc.country,
            "remote": loc.remote,
            "employment_type": raw.employment_type[:60],
            "url": raw.url[:800],
            "description_text": description,
            "content_hash": digest,
            "dedupe_key": key,
            "last_seen_at": now,
            "missed_runs": 0,
        }
        rule = normalize.classify(raw.title)
        if posting is None or posting.category_source != JobPosting.CategorySource.STAFF:
            if rule:
                fields["category"], fields["category_source"] = rule, JobPosting.CategorySource.RULE
            else:
                cached = (
                    JobPosting.objects.filter(content_hash=digest, category_source=JobPosting.CategorySource.MODEL)
                    .values_list("category", flat=True)
                    .first()
                )
                fields["category"] = cached or JobPosting.Category.OTHER
                fields["category_source"] = (
                    JobPosting.CategorySource.MODEL if cached else JobPosting.CategorySource.PENDING
                )
        if posting is None or posting.title != fields["title"]:
            fields["title_zh"] = ""  # filled from the term cache, or translated, after the crawl (titles.py)
        if posting is None:
            posting = JobPosting.objects.create(
                source=source,
                external_id=raw.external_id[:200],
                first_seen_at=now,
                posted_at=raw.posted_at or now,
                **fields,
            )
            run.created += 1
        else:
            if posting.status == JobPosting.Status.EXPIRED:
                fields["status"] = JobPosting.Status.ACTIVE
            if raw.posted_at:
                fields["posted_at"] = raw.posted_at
            touched_keys.add(posting.dedupe_key)
            for name, value in fields.items():
                setattr(posting, name, value)
            posting.save()
            run.updated += 1
        touched_keys.add(key)

    # Postings this run didn't see: count the miss, expire after three in a row
    missing = JobPosting.objects.filter(source=source, status=JobPosting.Status.ACTIVE).exclude(external_id__in=seen)
    missing.update(missed_runs=F("missed_runs") + 1)
    gone = JobPosting.objects.filter(
        source=source, status=JobPosting.Status.ACTIVE, missed_runs__gte=EXPIRE_AFTER_MISSED
    )
    touched_keys |= set(gone.values_list("dedupe_key", flat=True))
    run.expired = gone.update(status=JobPosting.Status.EXPIRED)
    resolve_duplicates(touched_keys)
    transaction.on_commit(invalidate_summary, robust=True)


def resolve_duplicates(keys: Iterable[str]) -> None:
    """For each dedupe key, the best active posting is canonical; the others point to it."""
    for key in {k for k in keys if k}:
        rows = list(JobPosting.objects.filter(dedupe_key=key, status=JobPosting.Status.ACTIVE).select_related("source"))
        if not rows:
            JobPosting.objects.filter(dedupe_key=key).update(canonical=None)
            continue
        best = min(rows, key=lambda p: (SOURCE_PRIORITY.get(p.source.kind, 1), p.first_seen_at, p.pk))
        JobPosting.objects.filter(pk=best.pk).update(canonical=None)
        JobPosting.objects.filter(dedupe_key=key).exclude(pk=best.pk).update(canonical=best)


def _finish(run: CrawlRun, source: JobSource, status: str, error: str) -> CrawlRun:
    run.status, run.error, run.finished_at = status, error[:2000], timezone.now()
    run.save()
    source.last_run_at, source.last_status = run.finished_at, status
    source.save(update_fields=["last_run_at", "last_status", "consecutive_failures", "updated_at"])
    return run


def _fail(run: CrawlRun, source: JobSource, exc: Exception) -> CrawlRun:
    source.consecutive_failures += 1
    if source.consecutive_failures >= BREAKER_AFTER_FAILURES and source.is_active:
        source.is_active = False
        source.save(update_fields=["is_active", "updated_at"])
        _notify_staff(source, f"Turned off after {source.consecutive_failures} failed runs: {exc!r}")
    return _finish(run, source, CrawlRun.Status.ERROR, repr(exc))


def _notify_staff(source: JobSource, message: str) -> None:
    staff = get_user_model().objects.filter(is_active=True, is_staff=True)
    for user in staff:
        if user.is_superuser or user.has_perm("jobs.change_jobsource"):
            notify(
                user,
                Notification.Verb.JOB_SOURCE_DISABLED,
                target_type="job_source",
                target_id=source.pk,
                data={"name": source.company, "message": message[:300], "admin_url": _admin_url(source)},
            )


def _admin_url(source: JobSource) -> str:
    from django.urls import reverse

    path = reverse("admin:jobs_jobsource_change", args=[source.pk])
    return f"{settings.WAGTAILADMIN_BASE_URL.rstrip('/')}{path}"


def classify_pending(limit: int = 200) -> int:
    """Ask the fast model about postings the rules couldn't place. Returns how many were updated."""
    from agent_runtime.gateway import BudgetExceeded, ModelUnavailable
    from apps.agent.runtime_factory import get_llm

    from .classify import classify_with_model

    llm = get_llm("fast", feature="jobs_classify")
    done = 0
    pending = JobPosting.objects.filter(category_source=JobPosting.CategorySource.PENDING)[:limit]
    for posting in pending:
        cached = (
            JobPosting.objects.filter(
                content_hash=posting.content_hash, category_source=JobPosting.CategorySource.MODEL
            )
            .values_list("category", flat=True)
            .first()
        )
        if cached:
            category = cached
        elif not getattr(llm, "available", True):
            category = JobPosting.Category.OTHER  # offline: settle on "other" without a model
        else:
            try:
                category, _, _ = classify_with_model(llm, posting.title, posting.description_text)
            except (BudgetExceeded, ModelUnavailable):
                break  # the rest stay pending until the next run
        source = (
            JobPosting.CategorySource.MODEL
            if (cached or getattr(llm, "available", True))
            else JobPosting.CategorySource.DEFAULT
        )
        JobPosting.objects.filter(pk=posting.pk).update(category=category, category_source=source)
        done += 1
    if done:
        invalidate_summary()
    return done
