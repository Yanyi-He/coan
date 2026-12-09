"""RunStore backed by the ORM. Reviewers emit from worker threads, so events and usage are buffered
in memory and written by the run's own thread whenever a stage is saved, and once at the end."""

from __future__ import annotations

import threading
from typing import Any

from django.db.models import Max

from .models import ResumeReview, ReviewEvent

MAX_USAGE_ROWS = 80


class DjangoRunStore:
    def __init__(self, review: ResumeReview) -> None:
        self.review = review
        self._lock = threading.Lock()
        self._events: list[tuple[str, dict[str, Any]]] = []
        self._usage: list[dict[str, Any]] = []
        self._seq = review.events.aggregate(m=Max("seq"))["m"] or 0

    def load_artifacts(self) -> dict[str, dict[str, Any]]:
        return dict(self.review.artifacts)

    def save_artifact(self, stage: str, artifact: dict[str, Any]) -> None:
        self.review.artifacts = {**self.review.artifacts, stage: artifact}
        self.review.save(update_fields=["artifacts"])
        self.flush()

    def emit(self, type: str, payload: dict[str, Any]) -> None:
        with self._lock:
            self._events.append((type, payload))

    def record_usage(self, row: dict[str, Any]) -> None:
        with self._lock:
            self._usage.append(row)

    def flush(self) -> None:
        with self._lock:
            events, self._events = self._events, []
            usage, self._usage = self._usage, []
        if events:
            rows = []
            for type_, payload in events:
                self._seq += 1
                rows.append(ReviewEvent(review=self.review, seq=self._seq, type=type_, payload=payload))
            ReviewEvent.objects.bulk_create(rows)
        if usage:
            total = dict(self.review.usage or {})
            for row in usage:
                total["calls"] = total.get("calls", 0) + 1
                total["input_tokens"] = total.get("input_tokens", 0) + row.get("input_tokens", 0)
                total["output_tokens"] = total.get("output_tokens", 0) + row.get("output_tokens", 0)
                total["failed"] = total.get("failed", 0) + (0 if row.get("ok") else 1)
            total["rows"] = (list(total.get("rows", [])) + usage)[-MAX_USAGE_ROWS:]
            self.review.usage = total
            self.review.save(update_fields=["usage"])
