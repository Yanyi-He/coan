import pytest
from cryptography.fernet import Fernet
from django.core.management import call_command
from django.db import connection

from apps.core import fields
from apps.mentorship import services
from apps.mentorship.models import MentorshipProfile
from apps.mentorship.tests.test_services import PROFILE


def stored(pk: int) -> str:
    with connection.cursor() as cursor:
        cursor.execute("SELECT contact_value FROM mentorship_mentorshipprofile WHERE id = %s", [pk])
        return cursor.fetchone()[0]


@pytest.fixture
def make_contact(make_user):
    def make(value: str) -> MentorshipProfile:
        profile, _ = services.upsert_profile(make_user(), "mentor", {**PROFILE, "contact_value": value})
        return profile

    return make


@pytest.fixture
def keys(settings):
    old, new = Fernet.generate_key().decode(), Fernet.generate_key().decode()

    def use(*ks):
        settings.FIELD_ENCRYPTION_KEYS = list(ks)
        fields._fernet.cache_clear()

    yield old, new, use
    fields._fernet.cache_clear()


@pytest.mark.django_db
def test_rotation_moves_every_value_to_the_newest_key(keys, make_contact):
    old, new, use = keys
    use(old)
    contact = make_contact("wechat-id-123")
    use(new, old)  # new first, old still readable
    call_command("rotate_field_key")
    use(new)  # the old key is gone
    assert Fernet(new.encode()).decrypt(stored(contact.pk).encode()) == b"wechat-id-123"
    contact.refresh_from_db()
    assert contact.contact_value == "wechat-id-123"


@pytest.mark.django_db
def test_a_value_without_its_key_reads_empty_and_survives_a_save(keys, make_contact):
    old, new, use = keys
    use(old)
    contact = make_contact("wechat-id-123")
    ciphertext = stored(contact.pk)
    use(new)  # the key was lost
    contact = MentorshipProfile.objects.get(pk=contact.pk)
    assert contact.contact_value == ""
    contact.save()
    assert stored(contact.pk) == ciphertext  # nothing was overwritten
    use(old)
    contact.refresh_from_db()
    assert contact.contact_value == "wechat-id-123"
