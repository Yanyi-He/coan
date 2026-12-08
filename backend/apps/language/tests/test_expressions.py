from datetime import date

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.language.models import DailyExpression
from apps.language.seeding import seed_language
from apps.language.selectors import todays_expressions

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clear():
    cache.clear()


def test_seed_loads_sourced_expressions_and_retires_unsuitable_ones():
    n, _ = seed_language()
    assert n == 66 and DailyExpression.objects.filter(reviewed=True, is_active=True).count() == 66
    assert not DailyExpression.objects.exclude(origin_source_url__startswith="https://").exists()
    assert not DailyExpression.objects.filter(register="coarse").exists()
    for phrase in ("cloud your judgment", "first and last month's rent", "SIN"):
        assert DailyExpression.objects.filter(phrase=phrase, is_active=True).exists()
    # an entry seeded before it was retired is hidden, not deleted
    DailyExpression.objects.create(
        phrase="laugh my ass off",
        category="slang",
        register="coarse",
        meaning_en="x",
        meaning_zh="x",
        example_en="x",
        example_zh="x",
        origin_en="x",
        origin_zh="x",
        origin_source_name="Wiktionary",
        origin_source_url="https://en.wiktionary.org/",
        origin_certainty="probable",
        reviewed=True,
        is_active=True,
    )
    seed_language()  # idempotent
    assert DailyExpression.objects.count() == 67
    assert not DailyExpression.objects.get(phrase="laugh my ass off").is_active


def test_same_set_all_day_and_a_different_one_tomorrow():
    seed_language()
    day = date(2026, 11, 19)
    first = [e.pk for e in todays_expressions(day)]
    assert len(first) == 8 and first == [e.pk for e in todays_expressions(day)]
    assert first != [e.pk for e in todays_expressions(date(2026, 11, 20))]


def test_unreviewed_and_inactive_are_hidden():
    seed_language()
    DailyExpression.objects.update(reviewed=False)
    DailyExpression.objects.filter(phrase="break the ice").update(reviewed=True)
    DailyExpression.objects.filter(phrase="eh").update(reviewed=True, is_active=False)
    assert [e.phrase for e in todays_expressions(date(2026, 11, 19))] == ["break the ice"]


def test_endpoint():
    seed_language()
    body = APIClient().get("/api/v1/language/expressions/today").json()
    assert len(body["items"]) == 8 and body["date"]
    item = body["items"][0]
    assert {"phrase", "meaning_zh", "origin_en", "origin_source_url", "origin_certainty"} <= set(item)
