import pytest
from rest_framework.test import APIClient

from apps.accounts import services as accounts
from apps.core.names import name_in, to_pinyin

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("name", "latin"),
    [
        ("张浩", "Zhang Hao"),
        ("李娜", "Li Na"),
        ("张浩然", "Zhang Haoran"),
        ("欧阳娜娜", "Ouyang Nana"),
        ("曾小贤", "Zeng Xiaoxian"),
        ("吕方", "Lyu Fang"),
        ("老周", "Lao Zhou"),
        ("浩然", "Haoran"),
        ("Amy 李", "Amy Li"),
        ("Grace Chen", "Grace Chen"),
    ],
)
def test_chinese_nicknames_get_a_pinyin_spelling(name, latin):
    assert to_pinyin(name) == latin


def test_the_english_site_shows_the_spelling_and_the_chinese_site_the_nickname():
    assert name_in("陈雨", "Chen Yu", "chen_yu", "en") == "Chen Yu"
    assert name_in("陈雨", "Chen Yu", "chen_yu", "zh") == "陈雨"
    assert name_in("Grace", "", "grace", "zh") == "Grace"


def test_a_member_can_choose_their_own_spelling(make_user):
    user = make_user()
    accounts.update_profile(user, {"display_name": "陈雨"})
    assert user.name_latin == "Chen Yu"
    accounts.update_profile(user, {"name_latin": "Rain Chen"})
    accounts.update_profile(user, {"bio": "Mother of two.", "name_latin": "Rain Chen"})
    assert user.name_latin == "Rain Chen"
    profile = APIClient().get(f"/api/v1/users/{user.username}", {"lang": "en"}).json()
    assert profile["display_name"] == "Rain Chen"


def test_a_new_nickname_gets_a_new_spelling_when_the_form_sends_the_old_one(make_user):
    user = make_user()
    accounts.update_profile(user, {"display_name": "陈雨"})
    accounts.update_profile(user, {"display_name": "李娜", "name_latin": "Chen Yu"})
    assert user.name_latin == "Li Na"
