"""Load the bilingual markdown guides in ./knowledge into KnowledgeDocument rows."""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path
from typing import Any

from .models import KnowledgeDocument
from .runtime_factory import bump_kb_version

KNOWLEDGE_DIR = Path(__file__).parent / "knowledge"
_FRONT = re.compile(r"^---\n(.*?)\n---\n(.*)$", re.S)
_SECTION = re.compile(r"^## (en|zh)\s*$", re.M)


def parse(text: str) -> dict[str, Any]:
    match = _FRONT.match(text)
    if not match:
        raise ValueError("missing front matter")
    meta = dict(line.split(": ", 1) for line in match.group(1).splitlines() if ": " in line)
    parts = _SECTION.split(match.group(2))
    bodies = {parts[i]: parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}
    return {
        "slug": meta["slug"],
        "topic": meta["topic"],
        "title": {"en": meta["title_en"], "zh": meta["title_zh"]},
        "body": {"en": bodies.get("en", ""), "zh": bodies.get("zh", "")},
        "source_url": meta.get("source_url", ""),
        "reviewed_at": dt.date.fromisoformat(meta["reviewed"]),
    }


def load_all(directory: Path = KNOWLEDGE_DIR) -> int:
    count = 0
    for path in sorted(directory.glob("*.md")):
        data = parse(path.read_text(encoding="utf-8"))
        slug = data.pop("slug")
        KnowledgeDocument.objects.update_or_create(slug=slug, defaults={**data, "needs_review": False})
        count += 1
    bump_kb_version()
    return count
