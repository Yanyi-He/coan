import pytest
from django.contrib.auth.models import Permission
from django.core import mail
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.contact.models import ContactMessage
from apps.notifications.models import Notification

pytestmark = pytest.mark.django_db

URL = "/api/v1/contact/messages"


def payload(**overrides):
    return {
        "name": "Lin",
        "email": "lin@example.com",
        "topic": "employment",
        "message": "Do you review résumés for engineering roles?",
        "consent": True,
        **overrides,
    }


def test_message_is_stored_staff_notified_and_both_emails_sent(make_user, settings, django_capture_on_commit_callbacks):
    settings.CONTACT_INBOX = "team@example.org"
    admin = make_user(is_staff=True, is_superuser=True)
    reviewer = make_user(is_staff=True)
    reviewer.user_permissions.add(Permission.objects.get(codename="view_contactmessage"))
    bystander = make_user(is_staff=True)

    with django_capture_on_commit_callbacks(execute=True):
        res = APIClient().post(URL, payload(), format="json", HTTP_ACCEPT_LANGUAGE="en")
    assert res.status_code == 201, res.content

    msg = ContactMessage.objects.get()
    assert (msg.name, msg.topic, msg.lang, msg.user) == ("Lin", "employment", "en", None)
    notified = set(Notification.objects.filter(verb="contact_message").values_list("recipient_id", flat=True))
    assert notified == {admin.pk, reviewer.pk} and bystander.pk not in notified

    to_sender = [m for m in mail.outbox if m.to == ["lin@example.com"]]
    to_team = [m for m in mail.outbox if m.to == ["team@example.org"]]
    assert len(to_sender) == 1 and "received" in to_sender[0].subject
    assert len(to_team) == 1 and msg.message in to_team[0].body


def test_signed_in_sender_is_linked(make_user):
    member = make_user()
    client = APIClient()
    client.force_authenticate(member)
    assert client.post(URL, payload(), format="json").status_code == 201
    assert ContactMessage.objects.get().user == member


def test_team_inbox_falls_back_to_volunteer_inbox(settings, django_capture_on_commit_callbacks):
    settings.CONTACT_INBOX = ""
    settings.VOLUNTEER_INBOX = "volunteers@example.org"
    with django_capture_on_commit_callbacks(execute=True):
        assert APIClient().post(URL, payload(), format="json").status_code == 201
    assert any(m.to == ["volunteers@example.org"] for m in mail.outbox)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("email", "not-an-email"),
        ("message", "too short"),
        ("message", "x" * 4001),
        ("topic", "complaint"),
        ("consent", False),
        ("name", ""),
    ],
)
def test_invalid_input_is_rejected(field, value):
    res = APIClient().post(URL, payload(**{field: value}), format="json")
    assert res.status_code == 400
    assert field in res.json()["error"]["fields"]
    assert not ContactMessage.objects.exists()


def test_honeypot_is_accepted_but_dropped(django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        res = APIClient().post(URL, payload(website="http://spam.example"), format="json")
    assert res.status_code == 201
    assert not ContactMessage.objects.exists()
    assert mail.outbox == []


def test_throttled_after_five_messages_an_hour(monkeypatch):
    # DRF reads throttle settings when classes are defined, so patch the view instead of settings
    from rest_framework.throttling import ScopedRateThrottle

    from apps.contact.views import ContactMessageCreateView

    monkeypatch.setattr(ContactMessageCreateView, "throttle_classes", [ScopedRateThrottle])
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"contact": "5/hour"})
    cache.clear()
    client = APIClient()
    codes = [client.post(URL, payload(), format="json").status_code for _ in range(6)]
    assert codes == [201] * 5 + [429]
