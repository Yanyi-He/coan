"""Transactional outbox for Celery tasks (docs/adr/0005-durable-runs.md).

    with transaction.atomic():
        review = ResumeReview.objects.create(...)
        outbox.publish("career.run_review", str(review.pk))

`transaction.on_commit(task.delay)` alone loses the task when the broker is unreachable, or the process
stops, between the commit and the publish: the change is saved but its follow-up never runs, and no
retry can find a message that was never sent. Here the message is a row written in the same transaction
as the change, so the two commit together or not at all. After the commit it is sent at once (the fast
path); anything still pending after RELAY_AFTER seconds is sent by the `core.outbox_relay` beat task,
with backoff, up to MAX_ATTEMPTS times. Delivery is at least once, so every consumer is idempotent:
a review is claimed only while it is queued, an email carries its message id, rewards are recomputed.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from django.db import transaction
from django.utils import timezone
from kombu.exceptions import OperationalError

from .logging import request_id_var
from .models import OutboxMessage

log = logging.getLogger(__name__)

RELAY_AFTER = 15  # seconds a message may wait for its fast path before the relay sends it
MAX_ATTEMPTS = 10
BATCH = 100
KEEP_SENT_DAYS = 7


def publish(task: str, *args: Any, queue: str = "", countdown: int = 0, **kwargs: Any) -> OutboxMessage:
    msg = OutboxMessage.objects.create(
        task=task,
        args=list(args),
        kwargs=kwargs,
        queue=queue,
        countdown=countdown,
        available_at=timezone.now(),
        request_id=request_id_var.get() or "",
    )
    transaction.on_commit(lambda: _deliver(msg.pk))
    return msg


def _task(name: str) -> Any:
    from config.celery import app

    task = app.tasks.get(name)
    if task is None:  # a web process imports task modules only when something uses them
        app.loader.import_default_modules()
        task = app.tasks.get(name)
    if task is None:
        raise LookupError(f"No task is registered as {name!r}")
    return task


def delivery_key(msg: OutboxMessage) -> str:
    """Identifies one outbox message across redeliveries. The primary key alone is not enough: ids
    start again at 1 when a database is rebuilt, while Redis keeps the "already sent" marks for a
    week, so new emails would be skipped as duplicates. Creation time in microseconds tells them apart."""
    return f"{msg.pk}-{int(msg.created_at.timestamp() * 1_000_000)}"


def _send(msg: OutboxMessage) -> None:
    task = _task(msg.task)  # apply_async, unlike send_task, also runs in eager mode (tests)
    options: dict[str, Any] = {"headers": {"request_id": msg.request_id, "outbox_id": delivery_key(msg)}}
    if msg.queue:
        options["queue"] = msg.queue
    if msg.countdown:
        sent_or_created = msg.sent_at or msg.created_at
        left = msg.countdown - (timezone.now() - sent_or_created).total_seconds()
        if left > 0:
            options["countdown"] = int(left)
    task.apply_async(args=msg.args, kwargs=msg.kwargs, **options)


def _deliver(pk: int) -> bool:
    """Send one pending message and mark it. Returns True when it was sent."""
    msg = OutboxMessage.objects.filter(pk=pk, status=OutboxMessage.Status.PENDING).first()
    if msg is None:
        return False
    try:
        _send(msg)
    except (OperationalError, OSError, LookupError) as exc:  # broker down: leave it for the relay, with backoff
        attempts = msg.attempts + 1
        dead = attempts >= MAX_ATTEMPTS
        OutboxMessage.objects.filter(pk=pk).update(
            attempts=attempts,
            status=OutboxMessage.Status.DEAD if dead else OutboxMessage.Status.PENDING,
            available_at=timezone.now() + timedelta(seconds=min(600, 5 * 2**attempts)),
            last_error=f"{type(exc).__name__}: {exc}"[:300],
        )
        (log.error if dead else log.warning)(
            "outbox.send_failed", extra={"task": msg.task, "outbox_id": pk, "attempts": attempts}
        )
        return False
    OutboxMessage.objects.filter(pk=pk).update(
        status=OutboxMessage.Status.SENT, sent_at=timezone.now(), attempts=msg.attempts + 1
    )
    return True


def relay(now: Any = None) -> dict[str, int]:
    """Send what the fast path did not. Rows are locked with SKIP LOCKED, so relays can run side by side."""
    now = now or timezone.now()
    sent = failed = 0
    with transaction.atomic():
        due = list(
            OutboxMessage.objects.select_for_update(skip_locked=True)
            .filter(
                status=OutboxMessage.Status.PENDING,
                available_at__lte=now,
                created_at__lte=now - timedelta(seconds=RELAY_AFTER),
            )
            .values_list("pk", flat=True)[:BATCH]
        )
        for pk in due:
            if _deliver(pk):
                sent += 1
            else:
                failed += 1
    cleaned, _ = OutboxMessage.objects.filter(
        status=OutboxMessage.Status.SENT, sent_at__lt=now - timedelta(days=KEEP_SENT_DAYS)
    ).delete()
    return {"sent": sent, "failed": failed, "cleaned": cleaned}


def backlog(now: Any = None) -> dict[str, Any]:
    """For metrics: pending count, age of the oldest pending message in seconds, dead letters."""
    now = now or timezone.now()
    pending = OutboxMessage.objects.filter(status=OutboxMessage.Status.PENDING)
    oldest = pending.order_by("created_at").values_list("created_at", flat=True).first()
    return {
        "pending": pending.count(),
        "oldest_seconds": (now - oldest).total_seconds() if oldest else 0.0,
        "dead": OutboxMessage.objects.filter(status=OutboxMessage.Status.DEAD).count(),
    }
