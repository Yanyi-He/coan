"""Give listed job postings a Chinese title (apps.jobs.titles).

    python manage.py translate_job_titles --limit 200   # translate up to 200 uncached titles here
    python manage.py translate_job_titles --count       # how many listed postings have none yet

Manual translation uses the translation budget. Automatic crawls only use cached titles unless
JOBS_MODEL_ENRICHMENT is enabled.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand

from apps.jobs.selectors import visible
from apps.jobs.titles import fill_titles


class Command(BaseCommand):
    help = "Translate job titles into Chinese, from the term cache first."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--limit", type=int, default=200)
        parser.add_argument("--count", action="store_true")

    def handle(self, *args: Any, limit: int, count: bool, **opts: Any) -> None:
        if count:
            self.stdout.write(f"{visible().filter(title_zh='').count()} listed posting(s) without a Chinese title")
            return
        self.stdout.write(str(fill_titles(limit)))
