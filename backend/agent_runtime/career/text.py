"""Clean-up applied to model text before a member sees it. Stored artifacts keep the model's words."""

from __future__ import annotations

import re
from typing import Any

_CJK = r"㐀-䶿一-鿿豈-﫿"
_CJK_THEN_LATIN = re.compile(rf"([{_CJK}])([A-Za-z0-9])")
_LATIN_THEN_CJK = re.compile(rf"([A-Za-z0-9%])([{_CJK}])")

# Reviewer finding ids such as "hr-1" or "peer-12", alone or listed in brackets
_ID = r"(?:hr|hm|coach|peer|ats|writing)-\d+"
_ID_GROUP = re.compile(rf"\s*[（(]\s*{_ID}(?:\s*[、，,/和及]\s*(?:and\s+)?{_ID})*\s*[）)]", re.I)
_ID_ALONE = re.compile(rf"(?<![\w-]){_ID}(?![\w-])", re.I)

# Fields copied from the résumé or the posting, or used as identifiers: never touched
VERBATIM = frozenset(
    {
        "quote",
        "evidence_quote",
        "excerpt",
        "keywords",
        "missing_keywords",
        "bullets",
        "support",
        "refs",
        "target",
        "finding_ids",
        "id",
        "requirement_id",
        "path",
        "rule",
        "role",
        "dimension",
        "kind",
        "bucket",
        "matched_by",
        "family",
        "title",
        "original",
        "revised",
        "texts",
        "hidden",
        "entries",
        "strongest",
        "weakest",
        "detail",
        "unplaced_keywords",
        "decisions",
    }
)


def cjk_space(text: str) -> str:
    """Put a space between Chinese characters and Latin letters or digits."""
    return _LATIN_THEN_CJK.sub(r"\1 \2", _CJK_THEN_LATIN.sub(r"\1 \2", text))


def strip_finding_ids(text: str) -> str:
    """Remove internal finding ids the model wrote into member-facing text."""
    text = _ID_GROUP.sub("", text)
    text = _ID_ALONE.sub("", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def for_member(value: Any, *, lang: str, key: str | None = None) -> Any:
    """Apply the clean-up to every model-written string in a report, leaving verbatim fields alone."""
    if key in VERBATIM:
        return value
    if isinstance(value, str):
        value = strip_finding_ids(value)
        return cjk_space(value) if lang == "zh" else value
    if isinstance(value, list):
        return [for_member(v, lang=lang, key=key) for v in value]
    if isinstance(value, dict):
        return {k: for_member(v, lang=lang, key=k) for k, v in value.items()}
    return value
