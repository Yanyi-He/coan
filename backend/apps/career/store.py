"""RunStore backed by the ORM, with fencing (docs/adr/0005-durable-runs.md).

Reviewers emit from worker threads, so events and usage are buffered in memory and written by the run's
own thread whenever a stage is saved, and once at the end. Every write is conditional on the run's
`attempt` still being the one this worker claimed: if the reconciler gave the run to another worker,
the write matches no row and LeaseLost stops this one before it can overwrite the newer state.
"""

from __future__ import annotations

import threading
from datetime import datetime
from typing import Any

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from agent_runtime.harness import Budget

from .models import ResumeReview, ReviewEvent

MAX_USAGE_ROWS = 80


class LeaseLost(RuntimeError):
    """The run was claimed again (its attempt moved on) or deleted; this worker must stop writing."""


class DjangoRunStore:
    def __init__(self, review: ResumeReview, *, attempt: int, budget: Budget | None = None) -> None:
        self.review = review
        self.attempt = attempt
        self.budget = budget
        self._lock = threading.Lock()
        self._events: list[tuple[str, dict[str, Any], datetime]] = []
        self._usage: list[dict[str, Any]] = []
        self._seq = review.events.aggregate(m=Max("seq"))["m"] or 0
        self.first_seq = self._seq + 1

    @property
    def last_seq(self) -> int:
        return self._seq

    def guarded(self):
        return ResumeReview.objects.filter(pk=self.review.pk, attempt=self.attempt)

    def load_artifacts(self) -> dict[str, dict[str, Any]]:
        return dict(self.review.artifacts)

    @transaction.atomic
    def save_artifact(self, stage: str, artifact: dict[str, Any]) -> None:
        self.review.artifacts = {**self.review.artifacts, stage: artifact}
        if not self.guarded().update(artifacts=self.review.artifacts):
            raise LeaseLost(f"review {self.review.pk} attempt {self.attempt}")
        self.flush()

    def emit(self, type: str, payload: dict[str, Any]) -> None:
        with self._lock:
            self._events.append((type, payload, timezone.now()))

    def record_usage(self, row: dict[str, Any]) -> None:
        with self._lock:
            self._usage.append({**row, "run_attempt": self.attempt})

    def usage_totals(self) -> dict[str, Any]:
        with self._lock:
            usage, self._usage = self._usage, []
        total = dict(self.review.usage or {})
        for row in usage:
            total["calls"] = total.get("calls", 0) + 1
            total["input_tokens"] = total.get("input_tokens", 0) + row.get("input_tokens", 0)
            total["cached_input_tokens"] = total.get("cached_input_tokens", 0) + row.get("cached_input_tokens", 0)
            total["output_tokens"] = total.get("output_tokens", 0) + row.get("output_tokens", 0)
            total["cost"] = round(total.get("cost", 0.0) + row.get("cost", 0.0), 6)
            total["failed"] = total.get("failed", 0) + (0 if row.get("ok") else 1)
        if usage:
            total["rows"] = (list(total.get("rows", [])) + usage)[-MAX_USAGE_ROWS:]
        if self.budget is not None:
            total["budget"] = self.budget.snapshot()  # what a resumed run starts from
        return total

    @transaction.atomic
    def flush(self) -> None:
        with self._lock:
            events, self._events = self._events, []
        self.review.usage = self.usage_totals()
        if not self.guarded().update(usage=self.review.usage):
            raise LeaseLost(f"review {self.review.pk} attempt {self.attempt}")
        if events:
            rows = []
            for type_, payload, at in events:
                self._seq += 1
                rows.append(ReviewEvent(review=self.review, seq=self._seq, type=type_, payload=payload, created_at=at))
            ReviewEvent.objects.bulk_create(rows)
