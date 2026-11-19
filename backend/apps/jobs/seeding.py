"""Load seeds/sources.yaml into JobSource rows (idempotent; staff edits to is_active are kept)."""

from __future__ import annotations

from pathlib import Path

import yaml

from .models import JobSource

SEED_FILE = Path(__file__).parent / "seeds" / "sources.yaml"


def seed_sources(path: Path = SEED_FILE) -> tuple[int, int]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    created = updated = 0
    for row in data["sources"]:
        defaults = {
            "kind": row["kind"],
            "company": row["company"],
            "country": row.get("country", "CA"),
            "config": row.get("config") or {},
            "verified_at": row.get("verified_at"),
        }
        obj, was_created = JobSource.objects.get_or_create(
            key=row["key"], defaults={**defaults, "is_active": row.get("is_active", True)}
        )
        if was_created:
            created += 1
        else:
            for name, value in defaults.items():
                setattr(obj, name, value)
            obj.save()
            updated += 1
    return created, updated
