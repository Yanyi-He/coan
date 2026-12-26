from __future__ import annotations

from celery import shared_task
from httpx import HTTPError

from apps.core import tracing

from . import learning, services, trace
from .models import ResumeReview


# Routed to the "agents" queue and its own worker (settings.CELERY_TASK_ROUTES), so long reviews never
# delay email. acks_late off: a worker that dies mid-run must not get the message redelivered and pay
# for the finished stages again; the reconciler resumes the run from its last saved stage instead.
@shared_task(name="career.run_review", soft_time_limit=540, time_limit=600, acks_late=False)
def run_review(review_id: str) -> str | None:
    return services.run_review(review_id)


@shared_task(name="career.learn")
def learn(review_id: str) -> bool:
    return learning.learn(review_id)


# Only published when a collector is configured. A collector that is down costs a few retries and no more.
@shared_task(name="career.export_trace", autoretry_for=(OSError, HTTPError), retry_backoff=30, max_retries=3)
def export_trace(review_id: str, *, first_seq: int = 0, last_seq: int = 0) -> int:
    if not tracing.enabled():
        return 0
    review = (
        ResumeReview.objects.only("phase", "attempt", "recoveries", "status", "error_code", "lang", "inputs", "usage")
        .filter(pk=review_id)
        .first()
    )
    spans = trace.spans(review, first_seq=first_seq, last_seq=last_seq) if review else []
    if spans:
        tracing.send(spans)
    return len(spans)


@shared_task(name="career.reconcile")
def reconcile() -> dict[str, int]:
    return services.reconcile()


@shared_task(name="career.purge")
def purge() -> dict[str, int]:
    return services.purge()
