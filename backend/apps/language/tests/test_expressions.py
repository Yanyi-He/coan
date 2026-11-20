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


def test_seed_loads_sixty_sourced_expressions_including_the_requested_ones():
    n, _ = seed_language()
    assert n == 60 and DailyExpression.objects.filter(reviewed=True).count() == 60
    assert not DailyExpression.objects.exclude(origin_source_url__startswith="https://").exists()
    for phrase in ("cloud your judgment", "laugh my ass off"):
        assert DailyExpression.objects.filter(phrase=phrase).exists()
    assert DailyExpression.objects.get(phrase="laugh my ass off").register == "coarse"
    seed_language()  # idempotent
    assert DailyExpression.objects.count() == 60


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
