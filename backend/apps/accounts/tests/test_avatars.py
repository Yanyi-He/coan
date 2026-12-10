import pytest
from rest_framework.test import APIClient

from apps.accounts.avatars import ANIMAL_PRESETS, AVATAR_PRESETS, PEOPLE_PRESETS, default_preset_for, preset_url

pytestmark = pytest.mark.django_db


def test_library_has_people_and_animals():
    assert len(PEOPLE_PRESETS) == 24
    assert "animal-panda" in ANIMAL_PRESETS
    assert AVATAR_PRESETS == PEOPLE_PRESETS + ANIMAL_PRESETS
    assert preset_url("animal-moose") == "/avatars/animal-moose.svg"
    assert preset_url("animal-unicorn") is None


def test_default_avatar_is_always_a_person():
    # Adding the animals must not change the face of anyone who never picked one
    for name in ("lin", "Wei", "amira", "jean-luc", "小林", "x" * 30):
        assert default_preset_for(name) in PEOPLE_PRESETS


def test_member_can_pick_an_animal(make_user):
    client = APIClient()
    user = make_user()
    client.force_authenticate(user)
    res = client.patch("/api/v1/me", {"avatar_preset": "animal-raccoon"}, format="json")
    assert res.status_code == 200, res.content
    user.refresh_from_db()
    assert user.avatar_url == "/avatars/animal-raccoon.svg"


def test_unknown_avatar_is_rejected(make_user):
    client = APIClient()
    client.force_authenticate(make_user())
    res = client.patch("/api/v1/me", {"avatar_preset": "animal-unicorn"}, format="json")
    assert res.status_code == 400


def test_avatar_is_opt_in(make_user):
    # Members who never pick one get a monogram on the site, not a default cartoon
    user = make_user()
    user.avatar_preset = ""
    user.save(update_fields=["avatar_preset"])
    assert user.avatar_url is None
