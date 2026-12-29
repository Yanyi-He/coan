from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from django.db import connection
from django.utils import timezone

from apps.core.models import TermTranslation
from apps.jobs import tasks
from apps.jobs.adapters import ADAPTERS, RawJob
from apps.jobs.models import CrawlRun, JobPosting, JobSource

pytestmark = pytest.mark.django_db
TORONTO = ZoneInfo("America/Toronto")


@pytest.mark.parametrize(
    ("cadence", "now", "expected"),
    [
        ("daily", "2026-12-26 00:19", "2026-12-25 00:20"),
        ("daily", "2026-12-26 00:20", "2026-12-26 00:20"),
        ("daily", "2026-03-08 03:00", "2026-03-08 00:20"),
        ("daily", "2026-11-01 18:00", "2026-11-01 00:20"),
        ("weekly", "2026-12-28 00:19", "2026-12-21 00:20"),
        ("weekly", "2026-12-28 00:20", "2026-12-28 00:20"),
        ("weekly", "2027-01-01 15:20", "2026-12-28 00:20"),
        ("six_hourly", "2026-12-26 18:18", "2026-12-26 12:20"),
    ],
)
def test_toronto_schedule(settings, cadence, now, expected):
    settings.JOBS_CRAWL_SCHEDULE = cadence
    moment = datetime.fromisoformat(now).replace(tzinfo=TORONTO)
    assert tasks.crawl_window(moment) == datetime.fromisoformat(expected).replace(tzinfo=TORONTO)


@pytest.fixture
def board(settings):
    settings.JOBS_CRAWL_SCHEDULE = "daily"
    settings.JOBS_MODEL_ENRICHMENT = False
    return JobSource.objects.create(key="gh-test", kind="greenhouse", company="Test", config={})


def test_catch_up_only_once_and_do_not_call_models(board, monkeypatch):
    TermTranslation.objects.create(kind="title", key="software engineer", lang="zh", text="软件工程师")
    monkeypatch.setattr(tasks.classify_pending, "delay", lambda: pytest.fail("classification"))
    monkeypatch.setattr(tasks.translate_titles, "apply_async", lambda **kwargs: pytest.fail("translation"))
    monkeypatch.setattr(
        ADAPTERS["greenhouse"],
        "fetch",
        lambda *_: [
            RawJob("1", "Software Engineer", "Test", "Toronto, ON", "https://example.test/1"),
            RawJob("2", "Team Lead", "Test", "Toronto, ON", "https://example.test/2"),
        ],
    )
    JobSource.objects.create(key="disabled", kind="lever", company="Disabled", is_active=False)
    assert tasks.crawl_all(scheduled=True) == 1
    assert JobPosting.objects.get(external_id="1").title_zh == "软件工程师"
    assert JobPosting.objects.get(external_id="2").title_zh == ""
    assert tasks.crawl_source(board.pk, scheduled=True) == "not_due"
    assert tasks.crawl_all(scheduled=True) == 0
    assert tasks.translate_titles() == {} and tasks.classify_pending() == 0
    assert CrawlRun.objects.count() == 1
    JobSource.objects.filter(pk=board.pk).update(last_run_at=timezone.now() - timedelta(days=3))
    assert tasks.crawl_all(scheduled=True) == 1
    assert CrawlRun.objects.count() == 2 and JobPosting.objects.count() == 2


def test_off_busy_and_failed_sources_do_not_loop(board, settings, monkeypatch):
    settings.JOBS_CRAWL_SCHEDULE = "off"
    assert tasks.crawl_all(scheduled=True) == 0
    assert tasks.crawl_source(board.pk, scheduled=True) == "not_due"
    settings.JOBS_CRAWL_SCHEDULE = "daily"
    other = connection.copy()
    try:
        with other.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_lock(%s, %s)", (tasks.CRAWL_LOCK_NAMESPACE, board.pk))
            assert tasks.crawl_source(board.pk, scheduled=True) == "busy"
    finally:
        other.close()
    assert not CrawlRun.objects.exists()

    def fail(*_):
        raise ValueError("feed unavailable")

    monkeypatch.setattr(ADAPTERS["greenhouse"], "fetch", fail)
    assert tasks.crawl_all(scheduled=True) == 1
    assert tasks.crawl_all(scheduled=True) == 0
    assert CrawlRun.objects.get().status == "error"
    assert tasks.crawl_source(board.pk, scheduled=True) == "not_due"


def test_feed_errors_do_not_persist_aggregator_credentials(board, monkeypatch):
    board.kind = "adzuna"
    board.save()

    def fail(*_):
        raise ValueError("https://example.test/?app_key=secret")

    monkeypatch.setattr(ADAPTERS["adzuna"], "fetch", fail)
    assert tasks.crawl_source(board.pk) == "error"
    assert "secret" not in CrawlRun.objects.get().error


def test_offline_retries_once_without_disabling_sources(board, monkeypatch):
    now = datetime(2026, 12, 26, 1, tzinfo=TORONTO)
    monkeypatch.setattr(timezone, "now", lambda: now)

    def offline(*_):
        raise httpx.ConnectError("no connection")

    monkeypatch.setattr(ADAPTERS["greenhouse"], "fetch", offline)
    assert tasks.crawl_all(scheduled=True) == 1
    now += timedelta(minutes=15)
    assert tasks.crawl_all(scheduled=True) == 0
    now += timedelta(hours=2)
    assert tasks.crawl_all(scheduled=True) == 1
    now += timedelta(hours=3)
    assert tasks.crawl_all(scheduled=True) == 0
    board.refresh_from_db()
    assert board.consecutive_failures == 0 and board.is_active


def test_rate_limits_wait_for_next_day(board, monkeypatch):
    from apps.jobs.adapters.base import RobotsUnavailable

    def limited(*_):
        raise RobotsUnavailable("robots.txt answered 429")

    monkeypatch.setattr(ADAPTERS["greenhouse"], "fetch", limited)
    assert tasks.crawl_all(scheduled=True) == 1
    board.refresh_from_db()
    assert board.is_active and board.consecutive_failures == 0
    assert not tasks.is_due(board, tasks.crawl_window(timezone.now()) + timedelta(hours=23))


@pytest.mark.parametrize("status", ["ok", "error"])
def test_metered_feed_waits_for_minimum_interval(board, status):
    now = datetime(2026, 12, 26, 1, tzinfo=TORONTO)
    board.config = {"min_hours_between_runs": 20}
    board.last_run_at, board.last_status = now - timedelta(hours=4), status
    assert not tasks.is_due(board, now)
    assert tasks.is_due(board, now + timedelta(hours=16))


def test_status_distinguishes_success_from_failed_or_never_run_sources(board, settings):
    from io import StringIO

    from django.core.management import call_command

    second = JobSource.objects.create(key="offline", company="Missing", kind="lever", last_status="error")
    CrawlRun.objects.create(source=board, status="ok", finished_at=timezone.now())
    CrawlRun.objects.create(source=second, status="error", finished_at=timezone.now(), error="private-error-detail")
    out = StringIO()
    call_command("jobs_status", stdout=out)
    assert "1/2" in out.getvalue() and "offline: error" in out.getvalue()
    assert "private-error-detail" not in out.getvalue()
    settings.JOBS_CRAWL_SCHEDULE = "off"
    call_command("jobs_status", stdout=out)
    assert "Schedule: off" in out.getvalue()
