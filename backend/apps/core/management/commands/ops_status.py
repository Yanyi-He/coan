"""Print the state metrics (queues, outbox, reviews, model spend, connections) for a quick look on the
server, without Prometheus: `docker compose exec backend python manage.py ops_status`."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand

from apps.core.metrics import StateCollector


class Command(BaseCommand):
    help = "Show queue, outbox, review, spend and database state."

    def handle(self, *args: Any, **options: Any) -> None:
        for metric in StateCollector().collect():
            for sample in metric.samples:
                labels = ",".join(f"{k}={v}" for k, v in sample.labels.items())
                self.stdout.write(
                    f"{sample.name}{{{labels}}} {sample.value:g}" if labels else f"{sample.name} {sample.value:g}"
                )
