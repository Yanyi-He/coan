from __future__ import annotations

from celery import shared_task

from . import services


@shared_task(name="newsletter.deliver_pending", soft_time_limit=600, time_limit=660)
def deliver_pending() -> int:
    return services.deliver_pending()
