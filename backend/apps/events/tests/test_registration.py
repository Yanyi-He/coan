import datetime as dt
import threading

import pytest
from django.db import connection
from django.utils import timezone

from apps.core.exceptions import Conflict
from apps.events import services
from apps.events.models import Event, Registration


def make_event(organizer, capacity=2, **extra):
    start = timezone.now() + dt.timedelta(days=3)
    return services.create_event(
        organizer,
        {
            "title": {"en": "Info session"},
            "summary": {"en": "Bring questions."},
            "category": "info_session",
            "starts_at": start,
            "ends_at": start + dt.timedelta(hours=2),
            "capacity": capacity,
            "venue_name": "COAN",
            "address": "Toronto",
            "city": "Toronto",
            "contact_name": "COAN",
            "contact_email": "events@coan.example",
            **extra,
        },
    )


@pytest.mark.django_db
def test_waitlist_and_promotion(make_user, staff):
    event = make_event(staff, capacity=1)
    a, b = make_user(), make_user()
    assert services.register(a, event).status == "confirmed"
    assert services.register(b, event).status == "waitlisted"
    services.cancel_registration(a, event)
    assert Registration.objects.get(event=event, user=b).status == "confirmed"
    event.refresh_from_db()
    assert event.registered_count == 1


@pytest.mark.django_db
def test_duplicate_registration_is_rejected(make_user, staff):
    event = make_event(staff)
    user = make_user()
    services.register(user, event)
    with pytest.raises(Conflict):
        services.register(user, event)


@pytest.mark.django_db
def test_official_registration_sends_email_with_calendar(
    make_user, staff, mailoutbox, django_capture_on_commit_callbacks
):
    event = make_event(staff)
    with django_capture_on_commit_callbacks(execute=True):
        services.register(make_user(), event)
    assert len(mailoutbox) == 1
    assert mailoutbox[0].attachments[0][0] == "event.ics"


@pytest.mark.slow
@pytest.mark.django_db(transaction=True)
def test_concurrent_registrations_never_oversell(make_user, staff):
    event = make_event(staff, capacity=10)
    users = [make_user() for _ in range(40)]
    barrier = threading.Barrier(len(users))

    def attempt(user):
        try:
            barrier.wait()
            services.register(user, Event.objects.get(pk=event.pk))
        finally:
            connection.close()

    threads = [threading.Thread(target=attempt, args=(u,)) for u in users]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    event.refresh_from_db()
    assert event.registered_count == 10
    assert Registration.objects.filter(event=event, status="confirmed").count() == 10
    assert Registration.objects.filter(event=event, status="waitlisted").count() == 30


@pytest.mark.django_db
def test_community_event_approval_awards_organizer(make_user, staff):
    member = make_user()
    event = make_event(member)
    assert event.origin == "community"
    services.approve_event(staff, event)
    event.refresh_from_db()
    assert event.origin == "official"
    member.refresh_from_db()  # drop the point_account cached when the account was opened
    assert member.point_account.balance == 100 + 40 + 30
