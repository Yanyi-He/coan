from datetime import UTC, datetime, timedelta

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from apps.jobs.models import CrawlRun, JobPosting, JobSource

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()


@pytest.fixture
def board():
    return JobSource.objects.create(key="greenhouse-acme", kind="greenhouse", company="Acme", config={})


def post(source, n, **kw):
    now = timezone.now()
    defaults = {
        "title": f"Software Engineer {n}", "company": "Acme", "city": "Toronto", "province": "ON", "country": "CA",
        "category": "it", "url": f"https://jobs.example.test/{n}", "content_hash": f"h{n}", "dedupe_key": f"k{n}",
        "first_seen_at": now, "last_seen_at": now, "posted_at": now - timedelta(days=n),
    }  # fmt: skip
    return JobPosting.objects.create(source=source, external_id=str(n), **{**defaults, **kw})


def get(path, **params):
    return APIClient().get(f"/api/v1/jobs{path}", params)


def test_list_is_newest_first_with_pinned_on_top(board):
    post(board, 1)
    post(board, 2)
    pinned = post(board, 9, is_pinned=True)
    ids = [r["id"] for r in get("").json()["results"]]
    assert ids[0] == pinned.pk and len(ids) == 3


def test_only_active_canonical_postings_are_listed(board):
    keep = post(board, 1)
    post(board, 2, status="expired")
    post(board, 3, status="hidden")
    post(board, 4, canonical=keep)
    assert [r["id"] for r in get("").json()["results"]] == [keep.pk]


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"category": "business"}, {"b"}),
        ({}, {"b", "bc", "remote"}),  # Canada by default
        ({"country": "US"}, {"us"}),
        ({"country": "ALL"}, {"b", "us", "bc", "remote"}),
        ({"province": "bc"}, {"bc"}),
        ({"city": "vancouver"}, {"bc"}),
        ({"remote": "remote"}, {"remote"}),
        ({"q": "banker"}, {"b"}),
        ({"q": "Globex"}, set()),  # a US employer is hidden unless asked for
        ({"q": "Globex", "country": "ALL"}, {"us"}),
        ({"posted_within": "3"}, {"remote", "b"}),
    ],
)
def test_filters(board, params, expected):
    ids = {
        "b": post(board, 1, title="Relationship Banker", category="business").pk,
        "us": post(board, 4, company="Globex", city="Seattle", province="WA", country="US").pk,
        "bc": post(board, 10, city="Vancouver", province="BC").pk,
        "remote": post(board, 2, remote="remote", city="").pk,
    }
    found = {k for k, v in ids.items() if v in {r["id"] for r in get("", **params).json()["results"]}}
    assert found == expected


def test_card_shape_and_location(board):
    post(board, 1)
    card = get("").json()["results"][0]
    assert set(card) >= {"id", "title", "company", "location", "posted_at", "url", "source", "category", "remote"}
    assert card["location"] == "Toronto, ON"
    assert card["source"] == {"key": "greenhouse-acme", "kind": "greenhouse", "label": "Greenhouse"}


def test_aggregator_cards_carry_attribution():
    agg = JobSource.objects.create(key="adzuna-ca", kind="adzuna", company="Adzuna", config={"country": "ca"})
    post(agg, 1)
    assert get("").json()["results"][0]["source"]["attribution_url"] == "https://www.adzuna.ca"


def test_pagination(board):
    for n in range(25):
        post(board, n)
    page = get("", page_size=10).json()
    assert page["count"] == 25 and len(page["results"]) == 10 and page["next"]


def test_summary_counts_latest_and_cache_invalidation(board):
    for n in range(14):
        post(board, n)
    post(board, 20, category="admin", title="Receptionist")
    post(board, 21, country="US", city="Seattle", province="WA")  # not on the Canadian summary
    CrawlRun.objects.create(source=board, status="ok", finished_at=datetime(2026, 11, 18, 15, tzinfo=UTC))
    data = get("/summary").json()
    cats = {c["key"]: c for c in data["categories"]}
    assert data["total"] == 15 and list(cats) == ["it", "engineering", "business", "admin", "other"]
    assert cats["it"]["count"] == 14 and len(cats["it"]["latest"]) == 12
    assert data["updated_at"].startswith("2026-11-18")

    post(board, 30, category="engineering", title="Civil Engineer")
    assert get("/summary").json()["total"] == 15  # cached
    from apps.jobs.services import invalidate_summary

    invalidate_summary()
    assert get("/summary").json()["total"] == 16


def test_detail_has_excerpt_and_hides_inactive(board):
    p = post(board, 1, description_text="x" * 2000)
    body = get(f"/{p.pk}").json()
    assert len(body["description_excerpt"]) == 1200
    gone = post(board, 2, status="expired")
    assert get(f"/{gone.pk}").status_code == 404
