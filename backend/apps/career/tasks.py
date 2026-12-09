from __future__ import annotations

from celery import shared_task

from . import services


# Routed to the "agents" queue and its own worker (settings.CELERY_TASK_ROUTES), so long reviews never
# delay email. acks_late off: a worker that dies mid-run must not get the message redelivered and pay
# for the finished stages again; the reconciler resumes the run from its last saved stage instead.
@shared_task(name="career.run_review", soft_time_limit=540, time_limit=600, acks_late=False)
def run_review(review_id: str) -> str | None:
    return services.run_review(review_id)


@shared_task(name="career.reconcile")
def reconcile() -> dict[str, int]:
    return services.reconcile()


@shared_task(name="career.purge")
def purge() -> dict[str, int]:
    return services.purge()
