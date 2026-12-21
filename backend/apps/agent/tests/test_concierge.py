from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from agent_runtime.gateway import BudgetExceeded, ModelUnavailable
from agent_runtime.types import LLMResponse
from apps.agent import concierge
from apps.agent.concierge_routes import ROUTES
from apps.core import quota
from apps.core.exceptions import DomainError
from apps.core.throttling import network_of

URL = "/api/v1/agent/concierge"


class Desk:
    """A model that answers with canned JSON and records what it was sent."""

    available = True

    def __init__(self, **reply):
        self.reply = {"reply": "Start with the résumé review.", "routes": ["resume"], "handoff_settlement": False}
        self.reply.update(reply)
        self.calls: list[tuple[str, list[dict]]] = []
        self.error: Exception | None = None

    def complete(self, system, messages, *, max_tokens=800, **_):
        self.calls.append((system, messages))
        if self.error:
            raise self.error
        return LLMResponse(text=json.dumps(self.reply, ensure_ascii=False))


@pytest.fixture
def client_api():
    return APIClient()


@pytest.fixture
def desk(monkeypatch, db):
    cache.clear()
    model = Desk()
    monkeypatch.setattr(concierge, "get_llm", lambda *a, **k: model)
    return model


def ask(client, question="Can someone look at my résumé?", lang="en", **extra):
    return client.post(URL, {"question": question, **extra}, format="json", headers={"accept-language": lang})


def test_a_visitor_without_an_account_gets_an_answer_and_route_keys(client_api, desk):
    r = ask(client_api, previous=["hello"])
    assert r.status_code == 200
    assert r.json() == {
        "mode": "model",
        "reply": "Start with the résumé review.",
        "routes": ["resume"],
        "handoff_settlement": False,
    }
    sent = json.loads(desk.calls[0][1][0]["content"])
    assert sent == {"earlier_questions": ["hello"], "question": "Can someone look at my résumé?"}


def test_contact_details_never_reach_the_model(client_api, desk):
    ask(client_api, "Call me at 416-555-0199 or a@example.com", previous=["my sin is 123 456 789"])
    sent = desk.calls[0][1][0]["content"]
    assert "555" not in sent and "example.com" not in sent and "456" not in sent


def test_settling_in_questions_are_handed_to_the_advisor_not_listed_as_a_page(client_api, desk):
    desk.reply |= {"routes": ["settlement", "contact"], "handoff_settlement": False}
    data = ask(client_api, "How do I get a SIN?").json()
    assert data["handoff_settlement"] is True and data["routes"] == ["contact"]


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("See [our page](https://evil.example/x) now.", "en", "See our page now."),
        ("Write to help@evil.example or www.evil.example/a", "en", "Write to [email] or"),
        ("**Try** the `forum`.", "en", "Try the forum."),
        ("看看简历评审", "en", ""),
        ("Try the forum.", "zh", ""),
        ("可以先做简历评审。", "zh", "可以先做简历评审。"),
    ],
)
def test_replies_are_plain_text_in_the_interface_language(text, lang, expected):
    assert concierge.clean_reply(text, lang) == expected


def test_long_replies_end_at_a_sentence():
    text = "One sentence here. " * 60
    out = concierge.clean_reply(text, "en")
    assert len(out) <= concierge.MAX_REPLY_CHARS and out.endswith("here.")


def test_an_unknown_route_key_is_refused_by_the_schema(client_api, desk):
    desk.reply |= {"routes": ["https://evil.example"]}
    assert ask(client_api).json() == {"mode": "keywords", "reason": "unavailable"}
    assert len(desk.calls) == 2  # asked to repair once, then given up


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (ModelUnavailable("down", attempts=1), "unavailable"),
        (BudgetExceeded("spend"), "daily_limit"),
        (BudgetExceeded("time"), "unavailable"),
    ],
)
def test_a_failing_model_falls_back_to_keywords(client_api, desk, error, reason):
    desk.error = error
    assert ask(client_api).json() == {"mode": "keywords", "reason": reason}


def test_the_site_limit_and_the_spend_share_stop_model_calls(client_api, desk, settings, monkeypatch):
    settings.CONCIERGE = {**settings.CONCIERGE, "SITE_PER_DAY": 1}
    assert ask(client_api).json()["mode"] == "model"
    assert ask(client_api).json() == {"mode": "keywords", "reason": "daily_limit"}
    settings.CONCIERGE = {**settings.CONCIERGE, "SITE_PER_DAY": 99, "DAILY_SPEND": 0}
    assert ask(client_api).json()["reason"] == "daily_limit"
    settings.CONCIERGE = {**settings.CONCIERGE, "DAILY_SPEND": 1, "RESERVE_FOR_REVIEWS": 10_000}
    assert ask(client_api).json()["reason"] == "daily_limit"
    assert len(desk.calls) == 1 and quota.used("concierge.site") == 1


def test_switched_off_or_without_a_key_it_uses_no_quota(client_api, desk, settings):
    desk.available = False
    assert ask(client_api).json() == {"mode": "keywords", "reason": "off"}
    desk.available = True
    settings.CONCIERGE = {**settings.CONCIERGE, "ENABLED": False}
    assert ask(client_api).json() == {"mode": "keywords", "reason": "off"}
    assert quota.used("concierge.site") == 0 and desk.calls == []


def test_visitors_pass_the_check_once_and_then_use_the_pass(client_api, desk, settings, monkeypatch):
    settings.TURNSTILE_SECRET_KEY = "secret"
    checked = []

    def verify(request, token):
        checked.append(token)
        if token != "good":
            raise DomainError("no", code="challenge_required")

    monkeypatch.setattr(concierge.turnstile, "verify", verify)
    assert ask(client_api).json()["error"]["code"] == "challenge_required" and desk.calls == []
    given = ask(client_api, turnstile_token="good").json()["pass"]
    again = ask(client_api, **{"pass": given}).json()
    assert again["mode"] == "model" and "pass" not in again and checked == [None, "good"]
    # The pass belongs to one network
    other = client_api.post(URL, {"question": "hi", "pass": given}, format="json", REMOTE_ADDR="203.0.113.9")
    assert other.json()["error"]["code"] == "challenge_required"


def test_members_skip_the_check(client_api, desk, settings, make_user):
    settings.TURNSTILE_SECRET_KEY = "secret"
    client_api.force_authenticate(make_user())
    assert ask(client_api).json()["mode"] == "model"


def test_twenty_questions_an_hour_per_network(client_api, desk, settings, monkeypatch):
    from apps.agent.views import ConciergeView
    from apps.core.throttling import ScopedThrottle

    monkeypatch.setattr(ConciergeView, "throttle_classes", [ScopedThrottle])  # test settings turn limits off
    monkeypatch.setattr(ScopedThrottle, "THROTTLE_RATES", {**ScopedThrottle.THROTTLE_RATES, "concierge": "2/hour"})
    v6 = [f"2001:db8:1:2::{i}" for i in range(1, 4)]
    codes = [client_api.post(URL, {"question": "hi"}, format="json", REMOTE_ADDR=ip).status_code for ip in v6]
    assert codes == [200, 200, 429]
    assert client_api.post(URL, {"question": "hi"}, format="json", REMOTE_ADDR="2001:db8:1:3::1").status_code == 200


def test_nothing_the_visitor_typed_is_logged(client_api, desk, caplog):
    with caplog.at_level("INFO"):
        ask(client_api, "my very private question")
    assert "private" not in caplog.text and all("private" not in str(vars(r)) for r in caplog.records)


def test_question_length_is_checked(client_api, desk):
    assert ask(client_api, "x" * 501).status_code == 400
    assert ask(client_api, "").status_code == 400
    assert ask(client_api, previous=["a"] * 4).status_code == 400
    assert desk.calls == []


def test_networks():
    assert network_of("203.0.113.7") == "203.0.113.7"
    assert network_of("::ffff:203.0.113.7") == "203.0.113.7"
    assert network_of("2001:db8:1:2:aaaa::9") == "2001:db8:1:2::/64"
    assert network_of("not-an-address") == "not-an-address"


def test_the_frontend_has_an_address_for_every_key():
    source = Path(__file__).parents[4] / "frontend/src/content/concierge.ts"
    if not source.exists():
        pytest.skip("backend checked out alone")
    keys = re.findall(r'^    key: "(\w+)"', source.read_text(), re.M)
    assert sorted(keys) == sorted(ROUTES)
