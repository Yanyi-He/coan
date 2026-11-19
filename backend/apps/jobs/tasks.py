from __future__ import annotations

from celery import shared_task

from . import services
from .models import JobSource


@shared_task(name="jobs.crawl_all", time_limit=60)
def crawl_all() -> int:
    """Fan out one crawl task per active source."""
    ids = list(JobSource.objects.filter(is_active=True).values_list("pk", flat=True))
    for pk in ids:
        crawl_source.delay(pk)
    return len(ids)


@shared_task(name="jobs.crawl_source", soft_time_limit=270, time_limit=300, acks_late=True)
def crawl_source(source_id: int) -> str:
    source = JobSource.objects.filter(pk=source_id, is_active=True).first()
    if source is None:
        return "inactive"
    run = services.crawl_source(source)
    if run.status == "ok":
        classify_pending.delay()
    return run.status


@shared_task(name="jobs.classify_pending", soft_time_limit=270, time_limit=300)
def classify_pending() -> int:
    return services.classify_pending()
