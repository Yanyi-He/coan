"""Bilingual content is read in exactly the interface language; items without it are left out."""

import pytest
from rest_framework.test import APIClient

from apps.core.serializers import I18nTextField
from apps.mentorship.models import MentorshipProfile
from apps.shop.models import Product

pytestmark = pytest.mark.django_db


def test_products_without_the_interface_language_are_not_listed():
    Product.objects.create(
        slug="both",
        name={"en": "Mock interview", "zh": "模拟面试"},
        description={"en": "x"},
        category="service",
        points_price=10,
        stock=1,
    )
    Product.objects.create(
        slug="zh-only",
        name={"zh": "旧衣服"},
        description={"zh": "x"},
        category="community_item",
        points_price=10,
        stock=1,
    )
    en = APIClient().get("/api/v1/shop/products", {"lang": "en"}).json()["results"]
    zh = APIClient().get("/api/v1/shop/products", {"lang": "zh"}).json()["results"]
    assert [p["name"] for p in en] == ["Mock interview"]
    assert sorted(p["name"] for p in zh) == ["旧衣服", "模拟面试"]


def test_a_missing_half_reads_as_empty_not_the_other_language():
    field = I18nTextField()
    field._context = {}
    assert field.to_representation({"zh": "模拟面试"}) == ""


def test_text_typed_in_the_english_interface_is_stored_under_its_own_language():
    assert I18nTextField().to_internal_value("周六一起种树") == {"zh": "周六一起种树"}


def test_the_mentor_directory_lists_profiles_readable_in_the_interface_language(make_user):
    for user, headline in (
        (make_user(), "Data analyst happy to review résumés"),
        (make_user(), "会计师，帮你准备面试"),
    ):
        profile = MentorshipProfile.objects.create(
            user=user,
            role="mentor",
            headline=headline,
            occupation="",
            city="Toronto",
            bio="",
            public_consent_at="2026-12-01T00:00:00Z",
        )
        profile.text_language = "zh" if "会计" in headline else "en"
        profile.refresh_langs()
        profile.save()
    en = APIClient().get("/api/v1/mentorship/people", {"role": "mentor", "lang": "en"}).json()["results"]
    assert [p["headline"] for p in en] == ["Data analyst happy to review résumés"]
