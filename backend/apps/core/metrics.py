"""Prometheus metrics (docs/OPERATIONS.md, "Signals").

Two kinds, chosen so every number is right whichever process answers the scrape:

- Request latency, recorded where it happens. Gunicorn runs several worker processes, so the client
  library's multiprocess mode is on whenever PROMETHEUS_MULTIPROC_DIR is set (config/gunicorn.conf.py).
- State read at scrape time from Postgres and the broker: queue length and age, the outbox backlog,
  résumé-review latency percentiles and outcomes, model spend against the daily cap, database
  connections. Workers and beat need no metrics endpoint of their own: what they do lands in the
  database, and is measured there. A scrape costs about ten indexed queries.

GET /api/v1/metrics answers only with `Authorization: Bearer $METRICS_TOKEN` (or in DEBUG).
"""

from __future__ import annotations

import logging
import os
import shutil
import time
from collections.abc import Callable, Iterator
from typing import Any

from django.conf import settings
from django.db import connection
from django.http import HttpRequest, HttpResponse
from django.utils import timezone
from prometheus_client import REGISTRY, CollectorRegistry, Histogram, generate_latest, multiprocess
from prometheus_client.core import GaugeMetricFamily, Metric
from prometheus_client.exposition import CONTENT_TYPE_LATEST

log = logging.getLogger(__name__)

REQUEST_SECONDS = Histogram(
    "coan_http_request_duration_seconds",
    "Time to the response headers, by route template and status class. Streams count to their first byte.",
    ["method", "route", "status"],
    buckets=(0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0),
)

QUEUES = ("celery", "crawl", "agents")
QUANTILES = (0.5, 0.95, 0.99)


PROBES = {"api/v1/metrics", "api/v1/healthz", "api/v1/readyz"}
access = logging.getLogger("apps.core.access")


class MetricsMiddleware:
    """Latency and traffic per route template (never the raw path: ids would explode the label set),
    and one JSON access-log line per request, carrying the request id (gunicorn's access log is off)."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        started = time.perf_counter()
        response = self.get_response(request)
        seconds = time.perf_counter() - started
        match = getattr(request, "resolver_match", None)
        route = match.route if match and match.route else "unmatched"
        if route in PROBES:
            return response
        REQUEST_SECONDS.labels(request.method, route, f"{response.status_code // 100}xx").observe(seconds)
        access.info(
            "http.request",
            extra={
                "method": request.method,
                "route": route,
                "status": response.status_code,
                "duration_ms": round(seconds * 1000, 1),
                "user_id": getattr(getattr(request, "user", None), "pk", None),
            },
        )
        return response


def _gauge(name: str, doc: str, value: float | None = None, labels: list[str] | None = None) -> GaugeMetricFamily:
    g = GaugeMetricFamily(name, doc, labels=labels)
    if value is not None:
        g.add_metric([], value)
    return g


def _rows(sql: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
    with connection.cursor() as cursor:
        cursor.execute(sql, params or [])
        return cursor.fetchall()


def _reviews(now: Any) -> Iterator[Metric]:
    from apps.career.models import ResumeReview

    active = _gauge("coan_review_active", "Résumé reviews not finished yet, by status", labels=["status"])
    counts = dict(
        _rows(
            "SELECT status, count(*) FROM career_resumereview WHERE status = ANY(%s) GROUP BY status",
            [list(ResumeReview.ACTIVE)],
        )
    )
    for status in ResumeReview.ACTIVE:
        active.add_metric([status], counts.get(status, 0))
    yield active
    oldest = ResumeReview.objects.filter(status=ResumeReview.Status.QUEUED).order_by("queued_at")
    first = oldest.values_list("queued_at", flat=True).first()
    yield _gauge(
        "coan_review_oldest_queued_seconds",
        "Age of the oldest review waiting for a worker",
        (now - first).total_seconds() if first else 0.0,
    )
    for name, doc, expr, column in (
        (
            "coan_review_queue_wait_seconds",
            "Queued to claimed, reviews claimed in the last hour",
            "claimed_at - queued_at",
            "claimed_at",
        ),
        (
            "coan_review_duration_seconds",
            "Started to finished, reviews finished in the last hour",
            "finished_at - started_at",
            "finished_at",
        ),
    ):
        g = _gauge(name, doc, labels=["quantile"])
        cols = ", ".join(f"percentile_cont(%s) WITHIN GROUP (ORDER BY EXTRACT(EPOCH FROM {expr}))" for _ in QUANTILES)
        row = _rows(
            f"SELECT {cols} FROM career_resumereview "
            f"WHERE {column} >= now() - interval '1 hour' AND {expr} IS NOT NULL",
            list(QUANTILES),
        )[0]
        for q, value in zip(QUANTILES, row, strict=True):
            g.add_metric([str(q)], float(value or 0.0))
        yield g
    outcomes = _gauge("coan_review_finished_24h", "Reviews finished in the last 24 hours", labels=["status", "error"])
    for status, error, n in _rows(
        "SELECT status, error_code, count(*) FROM career_resumereview "
        "WHERE finished_at >= now() - interval '24 hours' GROUP BY status, error_code"
    ):
        outcomes.add_metric([status, error or "none"], n)
    yield outcomes


def _outbox(now: Any) -> Iterator[Metric]:
    from . import outbox

    backlog = outbox.backlog(now)
    yield _gauge("coan_outbox_pending", "Tasks written but not yet handed to the broker", backlog["pending"])
    yield _gauge("coan_outbox_oldest_pending_seconds", "Age of the oldest unsent task", backlog["oldest_seconds"])
    yield _gauge("coan_outbox_dead", "Tasks the relay gave up on (need a look)", backlog["dead"])


def _spend(now: Any) -> Iterator[Metric]:
    from apps.agent.runtime_factory import site_governor

    snap = site_governor().snapshot()
    yield _gauge("coan_llm_spend_limit", "Most the site may spend on models today", snap["limit"])
    yield _gauge("coan_llm_reserved", "Spend held by requests in flight", snap["reserved"])
    spent = _gauge("coan_llm_spend_today", "Model spend today, by feature", labels=["feature"])
    requests = _gauge("coan_llm_requests_today", "Model requests today, by feature", labels=["feature"])
    cached = _gauge(
        "coan_llm_cached_input_tokens_today", "Input tokens served from the provider's cache", labels=["feature"]
    )
    for feature, f in snap["features"].items():
        spent.add_metric([feature], f["spent"])
        requests.add_metric([feature], f["requests"])
        cached.add_metric([feature], f["cached_input_tokens"])
    yield spent
    yield requests
    yield cached


def _database(now: Any) -> Iterator[Metric]:
    g = _gauge("coan_db_connections", "Connections to this database, by state", labels=["state"])
    for state, n in _rows(
        "SELECT coalesce(state, 'other'), count(*) FROM pg_stat_activity WHERE datname = current_database() GROUP BY 1"
    ):
        g.add_metric([state], n)
    yield g
    yield _gauge("coan_db_max_connections", "Postgres max_connections", float(_rows("SHOW max_connections")[0][0]))


def _broker(now: Any) -> Iterator[Metric]:
    import redis

    client = redis.Redis.from_url(settings.CELERY_BROKER_URL, socket_timeout=1, socket_connect_timeout=1)
    try:
        g = _gauge("coan_queue_length", "Messages waiting in each Celery queue", labels=["queue"])
        for queue in QUEUES:
            g.add_metric([queue], client.llen(queue))
        yield g
    finally:
        client.close()


def _disk(now: Any) -> Iterator[Metric]:
    """The disk under the media volume. On the server every Docker volume, the database's included,
    lives on it, and Postgres stops when it fills up."""
    path = os.path.abspath(settings.MEDIA_ROOT)
    while not os.path.exists(path):  # a fresh install before the first upload; "/" always exists
        path = os.path.dirname(path)
    usage = shutil.disk_usage(path)
    yield _gauge("coan_disk_free_bytes", "Free space on the disk that holds the volumes", usage.free)
    yield _gauge("coan_disk_size_bytes", "Size of the disk that holds the volumes", usage.total)


def _translation(now: Any) -> Iterator[Metric]:
    from .translate import pending_count

    doc = "Member items shown in one language only, waiting for a translation"
    yield _gauge("coan_translation_pending", doc, pending_count())


SOURCES: dict[str, Callable[[Any], Iterator[Metric]]] = {
    "reviews": _reviews,
    "translation": _translation,
    "outbox": _outbox,
    "spend": _spend,
    "database": _database,
    "broker": _broker,
    "disk": _disk,
}


class StateCollector:
    """Reads the state metrics at scrape time. A source that fails is counted and skipped."""

    def collect(self) -> Iterator[Metric]:
        now = timezone.now()
        errors = _gauge("coan_metrics_source_up", "1 when the source answered this scrape", labels=["source"])
        for name, source in SOURCES.items():
            try:
                metrics = list(source(now))
            except Exception:
                log.warning("metrics.source_failed", extra={"source": name}, exc_info=True)
                errors.add_metric([name], 0)
                continue
            errors.add_metric([name], 1)
            yield from metrics
        yield errors


def metrics_view(request: HttpRequest) -> HttpResponse:
    token = getattr(settings, "METRICS_TOKEN", "")
    allowed = (token and request.headers.get("Authorization") == f"Bearer {token}") or (settings.DEBUG and not token)
    if not allowed:
        return HttpResponse(status=404)
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        process = CollectorRegistry()
        multiprocess.MultiProcessCollector(process)
    else:
        process = REGISTRY
    state = CollectorRegistry()
    state.register(StateCollector())
    return HttpResponse(generate_latest(process) + generate_latest(state), content_type=CONTENT_TYPE_LATEST)
