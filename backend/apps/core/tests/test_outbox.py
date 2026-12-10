"""Transactional outbox: a task is published if and only if its transaction commits, at least once."""

from datetime import timedelta
from unittest import mock

import pytest
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from kombu.exceptions import OperationalError

from apps.core import outbox
from apps.core.models import OutboxMessage
from apps.core.tasks import send_email_task


@pytest.mark.django_db(transaction=True)
def test_a_task_is_published_only_if_its_transaction_commits():
    sent = []
    with mock.patch.object(outbox, "_send", side_effect=lambda m: sent.append(m.task)):
        with pytest.raises(RuntimeError), transaction.atomic():
            outbox.publish("agent.apply_turn_reward", 1)
            raise RuntimeError("the change is rolled back")
        assert not OutboxMessage.objects.exists() and sent == []
        with transaction.atomic():
            msg = outbox.publish("agent.apply_turn_reward", 2)
            assert sent == []  # nothing leaves before the commit
    assert sent == ["agent.apply_turn_reward"]
    msg.refresh_from_db()
    assert msg.status == OutboxMessage.Status.SENT and msg.attempts == 1


@pytest.mark.django_db(transaction=True)
def test_a_publish_the_broker_refused_is_sent_later_by_the_relay():
    with mock.patch.object(outbox, "_send", side_effect=OperationalError("broker down")), transaction.atomic():
        msg = outbox.publish("agent.apply_turn_reward", 3)
    msg.refresh_from_db()
    assert msg.status == OutboxMessage.Status.PENDING and msg.attempts == 1
    assert "broker down" in msg.last_error
    assert outbox.backlog()["pending"] == 1

    sent = []
    with mock.patch.object(outbox, "_send", side_effect=lambda m: sent.append(m.pk)):
        assert outbox.relay()["sent"] == 0  # backing off, and still inside the fast path's window
        assert outbox.relay(now=timezone.now() + timedelta(minutes=1)) == {"sent": 1, "failed": 0, "cleaned": 0}
    assert sent == [msg.pk]
    assert outbox.backlog()["pending"] == 0


@pytest.mark.django_db
def test_a_message_is_given_up_after_max_attempts():
    msg = OutboxMessage.objects.create(
        task="agent.apply_turn_reward", args=[4], available_at=timezone.now(), attempts=outbox.MAX_ATTEMPTS - 1
    )
    with mock.patch.object(outbox, "_send", side_effect=OSError("connection refused")):
        assert outbox._deliver(msg.pk) is False
    msg.refresh_from_db()
    assert msg.status == OutboxMessage.Status.DEAD
    assert outbox.backlog()["dead"] == 1


@pytest.mark.django_db
def test_sent_messages_are_cleaned_after_a_week():
    old = timezone.now() - timedelta(days=outbox.KEEP_SENT_DAYS + 1)
    OutboxMessage.objects.create(task="x", available_at=old, status=OutboxMessage.Status.SENT, sent_at=old)
    assert outbox.relay()["cleaned"] == 1


@pytest.mark.django_db
def test_an_email_delivered_twice_is_sent_once(mailoutbox):
    cache.clear()
    args = ("contact_received", ["member@example.com"], "en", {"name": "Sam"}, [])
    send_email_task.apply(args=args, headers={"outbox_id": 41})
    send_email_task.apply(args=args, headers={"outbox_id": 41})
    send_email_task.apply(args=args, headers={"outbox_id": 42})
    assert len(mailoutbox) == 2


@pytest.mark.django_db
def test_a_rebuilt_database_does_not_reuse_delivery_keys():
    first = OutboxMessage.objects.create(task="x", available_at=timezone.now())
    key = outbox.delivery_key(first)
    assert outbox.delivery_key(OutboxMessage.objects.get(pk=first.pk)) == key  # stable across redeliveries
    OutboxMessage.objects.all().delete()
    again = OutboxMessage.objects.create(pk=first.pk, task="x", available_at=timezone.now())
    assert outbox.delivery_key(again) != key  # same id after a rebuild, different message


@pytest.mark.django_db(transaction=True)
def test_queue_email_goes_through_the_outbox(mailoutbox):
    from apps.core.tasks import queue_email

    with transaction.atomic():
        queue_email("contact_received", "member@example.com", "en", {"name": "Sam"})
        assert mailoutbox == []
    assert len(mailoutbox) == 1
    assert OutboxMessage.objects.get().status == OutboxMessage.Status.SENT


def test_staff_can_send_dead_messages_again(client, make_user):
    from django.urls import reverse

    dead = OutboxMessage.objects.create(
        task="core.send_email",
        status=OutboxMessage.Status.DEAD,
        attempts=10,
        available_at=timezone.now(),
        last_error="ConnectionError",
    )
    sent = OutboxMessage.objects.create(
        task="core.send_email", status=OutboxMessage.Status.SENT, available_at=timezone.now()
    )
    client.force_login(make_user(is_staff=True, is_superuser=True))
    url = reverse("admin:core_outboxmessage_changelist")
    resp = client.post(url, {"action": "send_again", "_selected_action": [dead.pk, sent.pk]})
    assert resp.status_code == 302
    dead.refresh_from_db()
    sent.refresh_from_db()
    assert (dead.status, dead.attempts, dead.last_error) == (OutboxMessage.Status.PENDING, 0, "")
    assert sent.status == OutboxMessage.Status.SENT  # never replayed
