from __future__ import annotations

from celery import shared_task

from . import services
from .models import JobSource

# Workday tenants share data centres and rate limits (see adapters.base.SHARED_HOSTS), and two
# crawl workers run at once, so Workday sources start this many seconds apart.
WORKDAY_STAGGER = 120


@shared_task(name="jobs.crawl_all", time_limit=60)
def crawl_all() -> int:
    """Fan out one crawl task per active source; Workday sources are staggered."""
    sources = list(JobSource.objects.filter(is_active=True).order_by("pk").values_list("pk", "kind"))
    workday = 0
    for pk, kind in sources:
        if kind == "workday":
            crawl_source.apply_async((pk,), countdown=workday * WORKDAY_STAGGER)
            workday += 1
        else:
            crawl_source.delay(pk)
    return len(sources)


@shared_task(name="jobs.crawl_source", soft_time_limit=270, time_limit=300, acks_late=True)
def crawl_source(source_id: int) -> str:
    source = JobSource.objects.filter(pk=source_id, is_active=True).first()
    if source is None:
        return "inactive"
    run = services.crawl_source(source)
    if run.status == "ok":
        classify_pending.delay()
        translate_titles.apply_async(countdown=120)  # sources finishing close together share one run
    return run.status


@shared_task(name="jobs.classify_pending", soft_time_limit=270, time_limit=300)
def classify_pending() -> int:
    return services.classify_pending()


@shared_task(name="jobs.translate_titles", soft_time_limit=540, time_limit=600)
def translate_titles(limit: int = 500) -> dict[str, int]:
    from .titles import fill_titles

    return fill_titles(limit)
