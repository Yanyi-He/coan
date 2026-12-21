"""The missing half of a bilingual field is filled by machine; a person's words are never replaced."""

import json
from datetime import timedelta

import pytest
from django.utils import timezone

from agent_runtime.types import LLMResponse
from apps.core import translate
from apps.events import services as events
from apps.events.models import Event
from apps.shop import services as shop
from apps.shop.models import Donation, Product

pytestmark = pytest.mark.django_db

DICTIONARY = {
    "周末徒步": "Weekend hike",
    "唐谷步道，大约八公里": "Don Valley trail, about eight kilometres",
    "带水和午饭": "Bring water and lunch",
    "周末徒步（改到周日）": "Weekend hike (moved to Sunday)",
    "电饭煲": "Rice cooker",
    "九成新，附说明书": "Nearly new, manual included",
}


class FakeLLM:
    available = True

    def __init__(self):
        self.sent: list[list[str]] = []

    def complete(self, system, messages, *, max_tokens=800, **_):
        texts = json.loads(messages[-1]["content"])
        self.sent.append(texts)
        return LLMResponse(
            text=json.dumps({"texts": [DICTIONARY.get(t, t) for t in texts]}, ensure_ascii=False), finish_reason="stop"
        )


@pytest.fixture
def llm(monkeypatch):
    fake = FakeLLM()
    monkeypatch.setattr(translate, "_llm", lambda: fake)
    monkeypatch.setattr(translate, "budget_allows", lambda: True)
    return fake


def event_data(**overrides):
    start = timezone.now() + timedelta(days=7)
    return {
        "title": {"zh": "周末徒步"},
        "summary": {"zh": "唐谷步道，大约八公里"},
        "body": {"zh": "带水和午饭"},
        "category": "social",
        "starts_at": start,
        "ends_at": start + timedelta(hours=4),
        "capacity": 12,
        "contact_name": "Organiser",
        "contact_email": "organiser@example.com",
        **overrides,
    }


def fill(obj, lang="en"):
    result = translate.run(obj._meta.label_lower, obj.pk, lang)
    obj.refresh_from_db()
    return result


def test_a_chinese_event_appears_on_the_english_site_once_translated(client, make_user, llm):
    event = events.create_event(make_user(), event_data())
    assert event.machine_langs["en"]["state"] == "pending"
    assert client.get(f"/api/v1/events/{event.slug}?lang=en").status_code == 404

    assert fill(event) == "done"
    assert event.title == {"zh": "周末徒步", "en": "Weekend hike"}
    body = client.get(f"/api/v1/events/{event.slug}?lang=en").json()
    assert (body["title"], body["machine_translated"]) == ("Weekend hike", True)
    assert client.get(f"/api/v1/events/{event.slug}?lang=zh").json()["machine_translated"] is False
    # A second delivery of the same task does nothing
    assert fill(event) == "fresh" and len(llm.sent) == 1


def test_updated_at_does_not_move_when_a_translation_is_written(make_user, llm):
    event = events.create_event(make_user(), event_data())
    event.refresh_from_db()
    before = event.updated_at
    fill(event)
    assert event.updated_at == before


def test_editing_the_original_drops_the_old_translation_and_asks_again(make_user, llm):
    user = make_user()
    event = events.create_event(user, event_data())
    fill(event)
    event = events.update_event(event, user, {"title": {"zh": "周末徒步（改到周日）"}})
    event.refresh_from_db()
    assert "en" not in event.title  # never an outdated translation
    assert event.machine_langs["en"]["state"] == "pending"
    fill(event)
    assert event.title["en"] == "Weekend hike (moved to Sunday)"


def test_a_corrected_half_belongs_to_a_person_from_then_on(make_user, llm):
    user = make_user()
    event = events.create_event(user, event_data())
    fill(event)
    event = events.update_event(event, user, {"title": {"en": "Sunday walk in the Don Valley"}})
    event.refresh_from_db()
    assert event.title == {"zh": "周末徒步", "en": "Sunday walk in the Don Valley"}  # the original stays
    event = events.update_event(event, user, {"summary": {"zh": "带水和午饭"}})
    fill(event)
    assert event.title["en"] == "Sunday walk in the Don Valley"
    assert event.summary["en"] == "Bring water and lunch"
    assert not event.is_machine_half("title", "en") and event.is_machine_half("summary", "en")


def test_an_event_written_in_both_languages_is_left_alone(make_user, llm):
    event = events.create_event(
        make_user(),
        event_data(
            title={"zh": "周末徒步", "en": "Hike"},
            summary={"zh": "唐谷", "en": "Don Valley"},
            body={"zh": "", "en": ""},
        ),
    )
    assert event.machine_langs == {}
    assert translate.run("events.event", event.pk, "en") == "skipped"
    assert llm.sent == []


def test_a_change_during_the_model_call_is_not_overwritten(make_user, llm, monkeypatch):
    event = events.create_event(make_user(), event_data())
    real = translate.translate_fields

    def slow(fields, **kw):
        Event.objects.filter(pk=event.pk).update(title={"zh": "周末徒步（改到周日）"})
        return real(fields, **kw)

    monkeypatch.setattr(translate, "translate_fields", slow)
    assert fill(event) == "stale"
    assert "en" not in event.title


def test_three_rejected_replies_leave_it_for_staff(make_user, llm):
    event = events.create_event(make_user(), event_data(title={"zh": "没有译文的标题"}))
    assert [fill(event) for _ in range(3)] == ["pending", "pending", "failed"]
    assert fill(event) == "needs_staff"
    # The backlog leaves it alone, and still picks up other items
    assert translate.backlog() == 0
    assert translate.pending_count() == 1


def test_a_donated_item_is_listed_in_the_donors_language_then_in_both(client, make_user, staff, llm):
    donation = Donation.objects.create(
        donor=make_user(), title="电饭煲", description="九成新，附说明书", category="kitchen", condition="like_new"
    )
    shop.review_donation(staff, donation, accept=True, list_points_price=100)
    product = Product.objects.get()
    assert product.name == {"zh": "电饭煲"} and product.machine_langs["en"]["state"] == "pending"
    fill(product)
    listed = client.get("/api/v1/shop/products?lang=en").json()["results"]
    assert [p["name"] for p in listed] == ["Rice cooker"]
    assert product.description["en"] == "Nearly new, manual included"
