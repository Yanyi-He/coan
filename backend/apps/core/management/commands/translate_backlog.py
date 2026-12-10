"""Queue translations for member content shown in one language only.

    python manage.py translate_backlog --limit 50        # queue up to 50 items for the crawl worker
    python manage.py translate_backlog --limit 5 --now   # translate in this process (rehearsal, debugging)
    python manage.py translate_backlog --count           # how many items are waiting

Beat runs the same sweep every two hours (core.translate_backlog). Spend stays inside
TRANSLATE_DAILY_SPEND_LIMIT either way.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand

from apps.core import translate
from apps.core.fields import SUPPORTED_LANGS


class Command(BaseCommand):
    help = "Queue (or run) translations for member content shown in one language only."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--limit", type=int, default=50)
        parser.add_argument("--now", action="store_true", help="Translate here instead of queueing")
        parser.add_argument("--count", action="store_true", help="Only report how many items are waiting")

    def handle(self, *args: Any, limit: int, now: bool, count: bool, **opts: Any) -> None:
        if count:
            self.stdout.write(f"{translate.pending_count()} item(s) shown in one language only")
            return
        if not now:
            self.stdout.write(f"Queued {translate.backlog(limit)} translation(s) on the crawl queue")
            return
        done = 0
        for label in translate.TRANSLATED_MODELS:
            model = translate._model(label)
            for obj in model.objects.filter(langs__len=1).order_by("-pk")[: limit * 2]:
                for lang in SUPPORTED_LANGS:
                    if done >= limit or lang == obj.source_language or not obj.has_text():
                        continue
                    result = translate.run(label, obj.pk, lang)
                    self.stdout.write(f"{label}:{obj.pk} → {lang}: {result}")
                    done += 1
