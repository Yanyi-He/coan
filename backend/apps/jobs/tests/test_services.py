from datetime import UTC, datetime

import pytest

from apps.jobs import services
from apps.jobs.adapters import ADAPTERS, RawJob, SourceBlocked, SourceSkipped
from apps.jobs.models import CrawlRun, JobPosting, JobSource
from apps.notifications.models import Notification

pytestmark = pytest.mark.django_db


def raw(external_id="1", title="Software Engineer", location="Toronto, ON", company="Acme", **kw):
    return RawJob(
        external_id=external_id,
        title=title,
        company=company,
        location_raw=location,
        url=f"https://jobs.example.test/{external_id}",
        posted_at=datetime(2026, 11, 10, tzinfo=UTC),
        description_html=kw.pop("description", "<p>Build things.</p>"),
        **kw,
    )


class FakeAdapter:
    kind = "greenhouse"

    def __init__(self):
        self.pages: list = []

    def fetch(self, client, source):
        result = self.pages.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


@pytest.fixture
def fake(monkeypatch):
    adapter = FakeAdapter()
    monkeypatch.setitem(ADAPTERS, "greenhouse", adapter)
    monkeypatch.setitem(ADAPTERS, "adzuna", adapter)
    return adapter


@pytest.fixture
def source():
    return JobSource.objects.create(
        key="greenhouse-acme", kind="greenhouse", company="Acme", config={"board_token": "acme"}
    )


def crawl(source):
    return services.crawl_source(source, client=object())


def test_first_crawl_creates_canadian_and_us_postings_only(fake, source):
    fake.pages.append([raw("1"), raw("2", location="Seattle, WA"), raw("3", location="Berlin, Germany")])
    run = crawl(source)
    assert (run.status, run.fetched, run.kept, run.created) == ("ok", 3, 2, 2)
    p = JobPosting.objects.get(external_id="1")
    assert (p.city, p.province, p.country, p.category, p.category_source) == ("Toronto", "ON", "CA", "it", "rule")
    assert p.description_text == "Build things."


def test_recrawl_is_idempotent_and_unchanged_content_is_not_rewritten(fake, source):
    fake.pages += [[raw("1")], [raw("1")]]
    crawl(source)
    before = JobPosting.objects.get().updated_at
    run = crawl(source)
    assert JobPosting.objects.count() == 1
    assert (run.created, run.updated) == (0, 0)
    p = JobPosting.objects.get()
    assert p.last_seen_at > p.first_seen_at and p.updated_at >= before


def test_changed_content_updates_the_row(fake, source):
    fake.pages += [[raw("1")], [raw("1", title="Senior Software Engineer")]]
    crawl(source)
    assert crawl(source).updated == 1
    assert JobPosting.objects.get().title == "Senior Software Engineer"


def test_postings_expire_after_three_missed_runs_and_come_back(fake, source):
    fake.pages += [[raw("1"), raw("2")], [raw("1")], [raw("1")], [raw("1")], [raw("1"), raw("2")]]
    crawl(source)
    for _ in range(2):
        crawl(source)
        assert JobPosting.objects.get(external_id="2").status == "active"
    assert crawl(source).expired == 1
    assert JobPosting.objects.get(external_id="2").status == "expired"
    crawl(source)
    assert JobPosting.objects.get(external_id="2").status == "active"


def test_failed_crawl_does_not_expire_anything(fake, source):
    fake.pages += [[raw("1")], RuntimeError("boom"), RuntimeError("boom"), RuntimeError("boom")]
    crawl(source)
    for _ in range(3):
        assert crawl(source).status == "error"
    p = JobPosting.objects.get()
    assert (p.status, p.missed_runs) == ("active", 0)


def test_circuit_breaker_turns_source_off_and_tells_staff(fake, source, make_user):
    admin = make_user(is_staff=True, is_superuser=True)
    fake.pages += [RuntimeError("down")] * 5
    for _ in range(5):
        crawl(source)
    source.refresh_from_db()
    assert not source.is_active and source.consecutive_failures == 5
    assert Notification.objects.filter(recipient=admin, verb="job_source_disabled").count() == 1


def test_success_resets_the_failure_count(fake, source):
    fake.pages += [RuntimeError("x"), [raw("1")]]
    crawl(source)
    crawl(source)
    source.refresh_from_db()
    assert source.consecutive_failures == 0 and source.last_status == "ok"


def test_skipped_source_is_not_a_failure(fake, source):
    fake.pages.append(SourceSkipped("no key"))
    run = crawl(source)
    source.refresh_from_db()
    assert run.status == "skipped" and source.consecutive_failures == 0 and source.is_active


def test_robots_block_turns_source_off(fake, source):
    fake.pages.append(SourceBlocked("robots.txt disallows"))
    assert crawl(source).status == "blocked"
    source.refresh_from_db()
    assert not source.is_active


def test_cross_source_duplicates_keep_the_employer_board(fake, source):
    agg = JobSource.objects.create(key="adzuna-ca", kind="adzuna", company="Adzuna", config={})
    fake.pages += [[raw("a1", company="Acme Inc.")], [raw("1")]]
    crawl(agg)  # the aggregator saw it first
    crawl(source)
    employer = JobPosting.objects.get(source=source)
    copy = JobPosting.objects.get(source=agg)
    assert employer.canonical is None and copy.canonical == employer


def test_duplicate_becomes_canonical_when_the_original_expires(fake, source):
    other = JobSource.objects.create(key="lever-acme", kind="greenhouse", company="Acme", config={})
    fake.pages += [[raw("1")], [raw("L1")]]
    crawl(source)
    crawl(other)
    first, second = JobPosting.objects.get(source=source), JobPosting.objects.get(source=other)
    assert second.canonical == first
    JobPosting.objects.filter(pk=first.pk).update(status="expired")
    services.resolve_duplicates([first.dedupe_key])
    second.refresh_from_db()
    assert second.canonical is None


def test_unclassified_titles_wait_for_the_model_then_settle_offline(fake, source):
    fake.pages.append([raw("1", title="Associate")])
    crawl(source)
    p = JobPosting.objects.get()
    assert (p.category, p.category_source) == ("other", "pending")
    assert services.classify_pending() == 1
    p.refresh_from_db()
    assert (p.category, p.category_source) == ("other", "default")  # offline in tests: no model call


def test_model_category_is_reused_for_identical_content(fake, source):
    fake.pages.append([raw("1", title="Associate")])
    crawl(source)
    JobPosting.objects.update(category="business", category_source="model")
    other = JobSource.objects.create(key="greenhouse-acme-2", kind="greenhouse", company="Acme", config={})
    p = JobPosting.objects.get()
    fake.pages.append([RawJob(**{**raw("9", title="Associate").__dict__, "url": p.url})])
    crawl(other)
    assert JobPosting.objects.get(source=other).category in {"business", "other"}


def test_staff_category_is_not_overwritten(fake, source):
    fake.pages += [[raw("1")], [raw("1", title="Software Engineer II")]]
    crawl(source)
    JobPosting.objects.update(category="business", category_source="staff")
    crawl(source)
    assert JobPosting.objects.get().category == "business"


def test_runs_are_recorded(fake, source):
    fake.pages.append([raw("1")])
    crawl(source)
    assert CrawlRun.objects.get().finished_at is not None


def test_crawl_all_staggers_workday_sources(db, monkeypatch):
    from apps.jobs import tasks
    from apps.jobs.models import JobSource

    JobSource.objects.all().delete()
    for i, kind in enumerate(["greenhouse", "workday", "workday", "lever", "workday"]):
        JobSource.objects.create(key=f"s{i}", kind=kind, company=f"C{i}", country="CA", config={})
    delayed: list[int] = []
    scheduled: list[tuple[int, int]] = []
    monkeypatch.setattr(tasks.crawl_source, "delay", lambda pk: delayed.append(pk))
    monkeypatch.setattr(
        tasks.crawl_source, "apply_async", lambda args, countdown: scheduled.append((args[0], countdown))
    )
    assert tasks.crawl_all() == 5
    assert len(delayed) == 2
    assert [c for _, c in scheduled] == [0, tasks.WORKDAY_STAGGER, 2 * tasks.WORKDAY_STAGGER]


def test_metered_source_runs_at_most_once_per_window(db):
    from django.utils import timezone

    from apps.jobs.models import CrawlRun, JobSource
    from apps.jobs.services import crawl_source

    src = JobSource.objects.create(
        key="adzuna-test",
        kind="adzuna",
        company="Adzuna",
        country="CA",
        config={"min_hours_between_runs": 20},
        last_status="ok",
        last_run_at=timezone.now(),
    )
    run = crawl_source(src)
    assert run.status == CrawlRun.Status.SKIPPED and "20 h" in run.error
    src.refresh_from_db()
    assert src.last_status == "ok"  # the next six-hourly run is still measured from the real one
    assert crawl_source(src).status == CrawlRun.Status.SKIPPED


def test_malformed_feed_never_expires_existing_postings(fake, source):
    fake.pages.extend([[raw()], [raw(title="")], [raw(title="")], [raw(title="")]])
    assert crawl(source).status == "ok"
    for _ in range(3):
        assert crawl(source).status == "error"
    posting = JobPosting.objects.get()
    assert posting.status == "active" and posting.missed_runs == 0


def test_rolled_back_crawl_finishes_without_publishing_counts_or_error_details(fake, source, monkeypatch):
    from apps.jobs import titles

    def fail(_):
        raise ValueError("private import detail")

    fake.pages.extend([[raw()], [raw("2")]])
    assert crawl(source).status == "ok"
    monkeypatch.setattr(titles, "apply_cached_titles", fail)
    run = crawl(source)
    run.refresh_from_db()
    assert run.status == "error" and run.finished_at and run.error == "storage: ValueError"
    assert run.fetched == 1 and (run.kept, run.created, run.updated, run.expired) == (0, 0, 0, 0)
    posting = JobPosting.objects.get()
    assert posting.external_id == "1" and posting.missed_runs == 0
    source.refresh_from_db()
    assert source.last_status == "error" and source.is_active


def test_failed_metered_feed_preserves_its_cooldown(fake, source):
    source.kind = "adzuna"
    source.config = {"min_hours_between_runs": 20}
    source.save()
    fake.pages.extend([RuntimeError("failed after several pages"), [raw()]])
    assert crawl(source).status == "error"
    assert crawl(source).status == "skipped"
    assert len(fake.pages) == 1
