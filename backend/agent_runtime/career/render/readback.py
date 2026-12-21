"""Read an exported file the way a hiring system does and check that every field is there, in order."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from ..extract import ExtractionError, extract
from .document import Document


@dataclass(frozen=True)
class Readback:
    recovered: float  # share of the fields found, 0..1
    missing: list[str]  # their paths
    in_order: bool
    text: str = ""  # what the hiring system would see

    def ok(self, threshold: float) -> bool:
        return self.recovered >= threshold and self.in_order


def _key(text: str) -> str:
    """Letters and digits only: line breaks, spaces, hyphens and bullet marks differ between readers."""
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def readback(data: bytes, filename: str, doc: Document) -> Readback:
    from .layout import drawable

    wanted = [(path, _key(drawable(text) if filename.endswith(".pdf") else text)) for path, text in doc.fields()]
    wanted = [(path, key) for path, key in wanted if key]
    try:
        text = extract(data, filename).text
    except ExtractionError:
        return Readback(0.0, [p for p, _ in wanted], False)
    found = _key(text)
    missing, position, in_order = [], 0, True
    for path, key in wanted:
        at = found.find(key, position)
        if at >= 0:
            position = at + len(key)
        elif key in found:
            in_order = False
        else:
            missing.append(path)
    share = 1 - len(missing) / len(wanted) if wanted else 0.0
    return Readback(share, missing, in_order, re.sub(r"\n{3,}", "\n\n", text))
