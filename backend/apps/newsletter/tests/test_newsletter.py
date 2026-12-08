from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone
from rest_framework.test import APIClient

from apps.newsletter import services
from apps.newsletter.models import Delivery, Issue, Subscriber

pytestmark = pytest.mark.django_db
CONSENT = "我同意接收 COAN 的月报，可随时退订。"


@pytest.fixture(autouse=True)
def _eager_mail(settings, django_capture_on_commit_callbacks):
    settings.CELERY_TASK_ALWAYS_EAGER = True
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.SITE_URL = "https://coan.example"
    settings.REST_FRAMEWORK = {
        **settings.REST_FRAMEWORK,
        "DEFAULT_THROTTLE_RATES": {
            **settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"],
            "newsletter": "1000/hour",
            "newsletter_link": "1000/hour",
        },
    }


def subscribe(client=None, **body):
    data = {"email": "Ana@Example.com", "consent": True, "consent_text": CONSENT, **body}
    return (client or APIClient()).post("/api/v1/newsletter/subscribe", data, format="json")


def test_subscribe_records_consent_and_sends_confirmation(django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        res = subscribe()
    assert res.status_code == 202
    sub = Subscriber.objects.get()
    assert sub.email == "ana@example.com" and sub.status == Subscriber.Status.PENDING
    assert sub.consent_text == CONSENT and sub.consent_source == "footer" and sub.consented_at
    assert len(mail.outbox) == 1 and "/newsletter/confirm?token=" in mail.outbox[0].body
    assert "ana@example.com" not in mail.outbox[0].body.split("token=")[1]  # the address is never in the link


def test_consent_is_required():
    res = subscribe(consent=False)
    assert res.status_code == 400 and not Subscriber.objects.exists()


def test_honeypot_answers_like_success_but_stores_nothing():
    res = subscribe(website="https://spam.example")
    assert res.status_code == 202 and not Subscriber.objects.exists() and not mail.outbox


def test_confirm_then_unsubscribe():
    services.subscribe(email="ana@example.com", lang="zh", consent_text=CONSENT)
    client = APIClient()
    res = client.post(
        "/api/v1/newsletter/confirm",
        {"token": services.confirm_token(Subscriber.objects.get(email="ana@example.com"))},
        format="json",
    )
    assert res.status_code == 200
    assert Subscriber.objects.get().status == Subscriber.Status.CONFIRMED
    res = client.post(
        "/api/v1/newsletter/unsubscribe",
        {"token": services.unsubscribe_token(Subscriber.objects.get(email="ana@example.com"))},
        format="json",
    )
    assert res.status_code == 200
    sub = Subscriber.objects.get()
    assert sub.status == Subscriber.Status.UNSUBSCRIBED and sub.unsubscribed_at


def test_tampered_and_expired_tokens_are_rejected(monkeypatch):
    services.subscribe(email="ana@example.com", lang="zh", consent_text=CONSENT)
    client = APIClient()
    bad = services.confirm_token(Subscriber.objects.get(email="ana@example.com"))[:-2] + "xx"
    assert client.post("/api/v1/newsletter/confirm", {"token": bad}, format="json").status_code == 400
    monkeypatch.setattr(services, "CONFIRM_MAX_AGE", timedelta(seconds=-1))
    res = client.post(
        "/api/v1/newsletter/confirm",
        {"token": services.confirm_token(Subscriber.objects.get(email="ana@example.com"))},
        format="json",
    )
    assert res.status_code == 400 and res.json()["error"]["code"] == "invalid_link"
    # an unsubscribe token cannot confirm, and the other way round
    assert (
        client.post(
            "/api/v1/newsletter/confirm",
            {"token": services.unsubscribe_token(Subscriber.objects.get(email="ana@example.com"))},
            format="json",
        ).status_code
        == 400
    )


def test_confirmed_address_is_not_reset_and_resends_are_spaced(django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        subscribe()
        subscribe()  # within the resend window: no second email
    assert len(mail.outbox) == 1
    services.confirm(services.confirm_token(Subscriber.objects.get(email="ana@example.com")))
    with django_capture_on_commit_callbacks(execute=True):
        res = subscribe()
    assert res.status_code == 202 and len(mail.outbox) == 1
    assert Subscriber.objects.get().status == Subscriber.Status.CONFIRMED


def make_confirmed(n):
    now = timezone.now()
    return [
        Subscriber.objects.create(
            email=f"p{i}@example.com",
            lang="en" if i % 2 else "zh",
            status=Subscriber.Status.CONFIRMED,
            consent_text=CONSENT,
            consented_at=now,
            confirmed_at=now,
        )
        for i in range(n)
    ]


def test_issue_goes_only_to_confirmed_in_their_language_with_unsubscribe(settings):
    make_confirmed(2)
    Subscriber.objects.create(email="pending@example.com", consent_text=CONSENT, consented_at=timezone.now())
    issue = Issue.objects.create(
        subject_zh="十二月月报", subject_en="December newsletter", body_zh="你好", body_en="Hello"
    )
    assert services.queue_issue(issue) == 2
    assert services.queue_issue(issue) == 0  # already queued
    assert services.deliver_pending(limit=10) == 2
    subjects = sorted(m.subject for m in mail.outbox)
    assert subjects == ["December newsletter", "十二月月报"]
    for m in mail.outbox:
        assert "/newsletter/unsubscribe?token=" in m.body and m.extra_headers["List-Unsubscribe"].startswith(
            "<https://"
        )
        assert settings.ORG_NAME in m.body
    issue.refresh_from_db()
    assert issue.status == Issue.Status.SENT


def test_daily_limit_spreads_sending_and_skips_people_who_left():
    subs = make_confirmed(5)
    issue = Issue.objects.create(subject_zh="a", subject_en="a", body_zh="b", body_en="b")
    services.queue_issue(issue)
    subs[0].status = Subscriber.Status.UNSUBSCRIBED
    subs[0].save()
    assert services.deliver_pending(limit=2) == 2  # the cap is on sends; skipping costs nothing
    assert services.deliver_pending(limit=2) == 0  # today's two are used up
    assert services.deliver_pending(limit=4) == 2  # next day (larger cap here): the rest go out
    assert Delivery.objects.filter(status=Delivery.Status.SKIPPED).count() == 1
    assert Delivery.objects.filter(status=Delivery.Status.SENT).count() == 4
    issue.refresh_from_db()
    assert issue.status == Issue.Status.SENT


def test_links_never_contain_the_address_and_tokens_are_unique():
    services.subscribe(email="ana@example.com", lang="zh", consent_text=CONSENT)
    services.subscribe(email="bo@example.com", lang="en", consent_text=CONSENT)
    a, b = Subscriber.objects.order_by("email")
    assert a.token != b.token and len(a.token) >= 30
    for token in (services.confirm_token(a), services.unsubscribe_token(a)):
        assert "ana" not in token and "@" not in token
