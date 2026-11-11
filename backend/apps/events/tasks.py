from __future__ import annotations

from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from . import services
from .models import Event


@shared_task
def send_upcoming_reminders() -> int:
    """Remind confirmed attendees of official events starting in the next 24 hours (once)."""
    now = timezone.now()
    due = Event.objects.filter(
        origin=Event.Origin.OFFICIAL,
        status=Event.Status.PUBLISHED,
        reminder_sent_at__isnull=True,
        starts_at__gt=now,
        starts_at__lte=now + timedelta(hours=24),
    )
    return sum(services.send_reminder(event) for event in due)


@shared_task
def complete_finished_events() -> int:
    finished = Event.objects.filter(status=Event.Status.PUBLISHED, ends_at__lt=timezone.now())
    count = 0
    for event in finished:
        services.complete_event(event)
        count += 1
    return count
