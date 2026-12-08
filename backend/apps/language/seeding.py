"""Load the expressions and reading sources into the database (idempotent)."""

from __future__ import annotations

from pathlib import Path

import yaml

from .models import DailyExpression, ReadingSource

DATA = Path(__file__).parent / "data"


def seed_language() -> tuple[int, int]:
    data = yaml.safe_load((DATA / "expressions.yaml").read_text(encoding="utf-8"))
    n_expr = 0
    for row in data["expressions"]:
        DailyExpression.objects.update_or_create(
            phrase__iexact=row["phrase"], defaults={**row, "reviewed": True, "is_active": True}
        )
        n_expr += 1
    # Entries taken off the site stay in the database (history) but are no longer shown.
    for phrase in data.get("retired") or []:
        DailyExpression.objects.filter(phrase__iexact=phrase).update(is_active=False)
    sources = yaml.safe_load((DATA / "reading_sources.yaml").read_text(encoding="utf-8"))["sources"]
    for row in sources:
        ReadingSource.objects.update_or_create(key=row["key"], defaults={**row, "verified_at": "2026-11-19"})
    return n_expr, len(sources)
