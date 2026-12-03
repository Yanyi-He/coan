"""At-least-once broker delivery with short, independently recoverable DB claims."""

import uuid
from datetime import timedelta

from confluent_kafka import Producer
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .config import option
from .models import OutboxEvent


@transaction.atomic
def claim_events(limit=100):
    now = timezone.now()
    rows = list(
        OutboxEvent.objects.select_for_update(skip_locked=True)
        .filter(
            delivered_at__isnull=True,
            available_at__lte=now,
        )
        .filter(Q(claim_expires_at__isnull=True) | Q(claim_expires_at__lte=now))
        .order_by("available_at", "created_at")[:limit]
    )
    token = uuid.uuid4()
    for row in rows:
        row.claim_token = token
        row.claim_expires_at = now + timedelta(seconds=45)
        row.attempts += 1
    OutboxEvent.objects.bulk_update(rows, ["claim_token", "claim_expires_at", "attempts"])
    return rows


def acknowledge(event, succeeded):
    updates = {"claim_token": None, "claim_expires_at": None}
    if succeeded:
        updates["delivered_at"] = timezone.now()
    else:
        updates["available_at"] = timezone.now() + timedelta(seconds=min(120, 2 ** min(event.attempts, 7)))
    OutboxEvent.objects.filter(pk=event.id, claim_token=event.claim_token, delivered_at__isnull=True).update(**updates)


def producer():
    config = {
        "bootstrap.servers": option("KAFKA_BROKERS"),
        "enable.idempotence": True,
        "acks": "all",
        "delivery.timeout.ms": 10000,
        "request.timeout.ms": 5000,
        "queue.buffering.max.kbytes": 16384,
        "security.protocol": option("KAFKA_SECURITY_PROTOCOL"),
    }
    if option("KAFKA_USERNAME"):
        config.update(
            {
                "sasl.mechanism": option("KAFKA_SASL_MECHANISM"),
                "sasl.username": option("KAFKA_USERNAME"),
                "sasl.password": option("KAFKA_PASSWORD"),
            }
        )
    return Producer(config)


def dispatch_batch(broker, limit=100):
    import json

    rows = claim_events(limit)
    delivered = set()
    for event in rows:

        def callback(error, message, event_id=event.id):
            if error is None:
                delivered.add(event_id)

        try:
            broker.produce(
                event.topic, key=event.key.encode(), value=json.dumps(event.payload).encode(), on_delivery=callback
            )
            broker.poll(0)
        except BufferError:
            break  # Unsubmitted rows are released below; no unbounded in-process queue.
    broker.flush(12)
    for event in rows:
        acknowledge(event, event.id in delivered)
    return len(delivered)
