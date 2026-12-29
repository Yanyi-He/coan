"""Check job freshness without fetching external pages or submitting model requests."""

from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import Count, Max, Q
from django.utils import timezone

from apps.jobs.models import CrawlRun, JobSource
from apps.jobs.selectors import DEFAULT_COUNTRY, visible
from apps.jobs.tasks import crawl_window


class Command(BaseCommand):
    help = "Show the current job refresh window, source coverage and Canadian listing counts."

    def handle(self, *args: Any, **options: Any) -> None:
        window = crawl_window(timezone.now())
        start = window.isoformat() if window else "off"
        self.stdout.write(f"Schedule: {settings.JOBS_CRAWL_SCHEDULE} ({settings.TIME_ZONE}), window: {start}")
        self.stdout.write(f"Automatic job model calls: {'enabled' if settings.JOBS_MODEL_ENRICHMENT else 'off'}")
        sources = JobSource.objects.filter(is_active=True).annotate(
            last_ok=Max("runs__finished_at", filter=Q(runs__status=CrawlRun.Status.OK))
        )
        if window:
            overdue = [s for s in sources if not s.last_ok or s.last_ok < window]
            self.stdout.write(f"Refreshed active sources: {len(sources) - len(overdue)}/{len(sources)}")
            for src in overdue:
                last = timezone.localtime(src.last_ok).isoformat() if src.last_ok else "never"
                self.stdout.write(f"  {src.key}: {src.last_status or 'pending'}, last success: {last}")
        disabled = JobSource.objects.filter(is_active=False).values_list("key", flat=True)
        if disabled:
            self.stdout.write(f"Disabled: {', '.join(disabled)}")
        counts = (
            visible()
            .filter(country=DEFAULT_COUNTRY)
            .aggregate(total=Count("pk"), original=Count("pk", filter=Q(title_zh="")))
        )
        self.stdout.write(f"Canada: {counts['total']} listings, {counts['original']} using original titles on zh")
