import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from apps.jobs.adapters.adzuna import parse_adzuna
from apps.jobs.adapters.ashby import parse_ashby
from apps.jobs.adapters.base import PoliteClient, RobotsUnavailable, SourceBlocked
from apps.jobs.adapters.greenhouse import parse_greenhouse
from apps.jobs.adapters.lever import parse_lever
from apps.jobs.adapters.workday import parse_posted_on, parse_workday

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIXTURES / name).read_text())


def test_greenhouse_fixture():
    jobs = parse_greenhouse(load("greenhouse_twilio.json"), "Twilio")
    assert len(jobs) == 4
    first = jobs[0]
    assert first.external_id == "8249615" and first.company == "Twilio"
    assert first.url.startswith("https://job-boards.greenhouse.io/twilio/jobs/")
    assert first.posted_at is not None and first.location_raw
    assert "&lt;" in first.description_html  # escaped HTML is cleaned later by html_to_text


def test_lever_fixture():
    jobs = parse_lever(load("lever_palantir.json"), "Palantir")
    assert len(jobs) == 3
    assert all(j.url.startswith("https://jobs.lever.co/palantir/") for j in jobs)
    assert jobs[0].posted_at.tzinfo is not None
    assert jobs[0].remote_hint == "hybrid" and jobs[0].employment_type == "Full-time"


def test_ashby_fixture_prefers_structured_address():
    jobs = parse_ashby(load("ashby_wealthsimple.json"), "Wealthsimple")
    assert len(jobs) == 4
    assert jobs[0].location_raw.startswith("Canada")
    assert jobs[0].remote_hint == "remote"
    assert jobs[0].url.startswith("https://jobs.ashbyhq.com/wealthsimple/")


def test_ashby_skips_unlisted():
    payload = {"jobs": [{"id": "1", "title": "Hidden", "isListed": False, "jobUrl": "https://x"}]}
    assert parse_ashby(payload, "X") == []


# Shapes as returned by the Workday career-site search and the Adzuna search on 2026-11-18
WORKDAY_PAGE = {
    "total": 2,
    "jobPostings": [
        {
            "title": "Retail Relationship Banker",
            "externalPath": "/job/Toronto-ON/Retail-Relationship-Banker_R260031984",
            "locationsText": "Toronto, ON, Canada",
            "postedOn": "Posted 3 Days Ago",
            "bulletFields": ["R260031984"],
        },
        {"title": "No path", "externalPath": "", "locationsText": "", "postedOn": "Posted Today"},
    ],
}
ADZUNA_PAGE = {
    "results": [
        {
            "id": "4321",
            "title": "Payroll Administrator",
            "company": {"display_name": "Example Payroll Co"},
            "location": {"area": ["Canada", "Ontario", "Toronto"], "display_name": "Toronto, Ontario"},
            "redirect_url": "https://www.adzuna.ca/land/ad/4321",
            "created": "2026-11-15T10:00:00Z",
            "description": "Process payroll…",
            "contract_time": "full_time",
        }
    ]
}


def test_workday_page():
    now = datetime(2026, 11, 18, tzinfo=UTC)
    jobs = parse_workday(WORKDAY_PAGE, host="bmo.wd3.myworkdayjobs.com", site="External", company="BMO", now=now)
    assert len(jobs) == 1
    job = jobs[0]
    assert job.external_id == "R260031984"
    assert job.url == "https://bmo.wd3.myworkdayjobs.com/External/job/Toronto-ON/Retail-Relationship-Banker_R260031984"
    assert job.posted_at == datetime(2026, 11, 15, tzinfo=UTC)


@pytest.mark.parametrize(
    ("text", "days"),
    [("Posted Today", 0), ("Posted Yesterday", 1), ("Posted 2 Days Ago", 2), ("Posted 30+ Days Ago", 30)],
)
def test_workday_posted_on(text, days):
    now = datetime(2026, 11, 18, tzinfo=UTC)
    assert (now - parse_posted_on(text, now)).days == days


def test_adzuna_page_rebuilds_location_and_attribution():
    (job,) = parse_adzuna(ADZUNA_PAGE, "ca")
    assert job.location_raw == "Toronto, Ontario, Canada"
    assert job.company == "Example Payroll Co"
    assert job.extra["attribution"] == "https://www.adzuna.ca"


def _client(handler, **kw):
    return PoliteClient(transport=httpx.MockTransport(handler), sleep=lambda s: None, min_interval=0, **kw)


def test_client_respects_robots_txt():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /careers/\n")
        return httpx.Response(200, json={})

    client = _client(handler)
    assert client.allowed("https://example.test/api/jobs")
    with pytest.raises(SourceBlocked):
        client.ensure_allowed("https://example.test/careers/")


def test_client_missing_robots_means_allowed():
    client = _client(lambda r: httpx.Response(404) if r.url.path == "/robots.txt" else httpx.Response(200, json=[]))
    assert client.allowed("https://example.test/anything")


def test_client_retries_rate_limits_then_succeeds():
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if len(calls) < 3:
            return httpx.Response(429, headers={"Retry-After": "1"})
        return httpx.Response(200, json={"ok": True})

    assert _client(handler, check_robots=False).get_json("https://example.test/jobs") == {"ok": True}
    assert len(calls) == 3


def test_client_gives_up_after_max_attempts():
    client = _client(lambda r: httpx.Response(503), check_robots=False, max_attempts=2)
    with pytest.raises(httpx.HTTPStatusError):
        client.get_json("https://example.test/jobs")


def test_client_does_not_retry_client_errors():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(404)

    with pytest.raises(httpx.HTTPStatusError):
        _client(handler, check_robots=False).get_json("https://example.test/jobs")
    assert len(calls) == 1


def test_unreachable_robots_txt_stops_the_run():
    client = _client(lambda r: httpx.Response(429), max_attempts=2)
    with pytest.raises(RobotsUnavailable):
        client.allowed("https://example.test/jobs")


def test_robots_txt_server_error_stops_the_run():
    client = _client(lambda r: httpx.Response(503), max_attempts=1)
    with pytest.raises(RobotsUnavailable):
        client.ensure_allowed("https://example.test/jobs")


# -- pacing shared hosts -------------------------------------------------------------------------
def test_workday_tenants_share_one_pacing_bucket():
    from apps.jobs.adapters.base import pace_key

    assert pace_key("bmo.wd3.myworkdayjobs.com") == ("wd3.myworkdayjobs.com", 3.0)
    assert pace_key("td.wd3.myworkdayjobs.com")[0] == pace_key("bmo.wd3.myworkdayjobs.com")[0]
    assert pace_key("nvidia.wd5.myworkdayjobs.com")[0] == "wd5.myworkdayjobs.com"
    assert pace_key("boards-api.greenhouse.io") == ("boards-api.greenhouse.io", 0.0)


def test_requests_to_two_workday_tenants_are_spaced():
    slept: list[float] = []
    clock = [100.0]

    def fake_sleep(seconds: float) -> None:
        slept.append(seconds)
        clock[0] += seconds

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={})

    import apps.jobs.adapters.base as base

    original = base.time.monotonic
    base.time.monotonic = lambda: clock[0]
    try:
        client = PoliteClient(
            transport=httpx.MockTransport(handler), sleep=fake_sleep, min_interval=0, check_robots=False
        )
        client.request("GET", "https://bmo.wd3.myworkdayjobs.com/a")
        client.request("GET", "https://td.wd3.myworkdayjobs.com/b")
        client.request("GET", "https://boards-api.greenhouse.io/c")  # different service: not delayed
    finally:
        base.time.monotonic = original
    assert slept == [3.0]


@pytest.mark.parametrize(
    ("parse", "empty"),
    [
        (lambda p: parse_greenhouse(p, "Acme"), {"jobs": []}),
        (lambda p: parse_ashby(p, "Acme"), {"jobs": []}),
        (lambda p: parse_lever(p, "Acme"), []),
        (lambda p: parse_adzuna(p, "ca"), {"results": []}),
        (
            lambda p: parse_workday(p, host="test", site="jobs", company="Acme", now=datetime.now(UTC)),
            {"jobPostings": []},
        ),
    ],
)
def test_only_explicit_empty_lists_count_as_empty_boards(parse, empty):
    assert parse(empty) == []
    for malformed in ({}, {"error": "unavailable"}, {"jobs": {}}, [None]):
        with pytest.raises(ValueError, match="expected a list"):
            parse(malformed)


def test_workday_board_with_only_broken_links_is_not_empty():
    with pytest.raises(ValueError, match="without job paths"):
        parse_workday(
            {"jobPostings": [{"title": "Engineer"}]}, host="test", site="jobs", company="Acme", now=datetime.now(UTC)
        )
