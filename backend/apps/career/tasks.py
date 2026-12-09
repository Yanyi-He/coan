from __future__ import annotations

from celery import shared_task

from . import services


@shared_task(name="career.run_review", soft_time_limit=540, time_limit=600, acks_late=False)
def run_review(review_id: str) -> str | None:
    # acks_late off: a run that crashed a worker must not be redelivered and pay for its model calls twice.
    return services.run_review(review_id)


@shared_task(name="career.purge")
def purge() -> dict[str, int]:
    return services.purge()
