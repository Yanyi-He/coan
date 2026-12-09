"""Remove contact details before any text reaches a model.

The header of a résumé (its first lines, before the first section heading) holds the name,
phone, email, address and personal links. Those lines are replaced with placeholders; anywhere
else in the document, emails, phone numbers, URLs and postal codes are replaced inline.
Nothing removed here is stored by the review: S3a never renders the résumé back.
"""

from __future__ import annotations

import re

from .parse import is_heading

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(
    r"(?<!\d)(?:\+?1[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)|(?<!\d)\+?\d{2,3}[\s-]?\d{3,4}[\s-]?\d{4}(?!\d)"
)
URL = re.compile(r"(?:https?://|www\.)\S+|\b(?:linkedin\.com|github\.com)/\S+", re.I)
POSTAL_CA = re.compile(r"\b[ABCEGHJ-NPRSTVXY]\d[ABCEGHJ-NPRSTV-Z][ -]?\d[ABCEGHJ-NPRSTV-Z]\d\b", re.I)
STREET = re.compile(
    r"\b\d{1,6}\s+(?:[A-Z][\w'.-]*\s+){1,4}(?:St|Street|Ave|Avenue|Rd|Road|Blvd|Dr|Drive|Way|Cres|Crescent|Ct|Court|Lane|Ln)\b\.?",
    re.I,
)

PLACEHOLDERS = ("[NAME]", "[EMAIL]", "[PHONE]", "[LINK]", "[ADDRESS]")


def redact_inline(text: str) -> str:
    text = EMAIL.sub("[EMAIL]", text)
    text = URL.sub("[LINK]", text)
    text = POSTAL_CA.sub("[ADDRESS]", text)
    text = STREET.sub("[ADDRESS]", text)
    return PHONE.sub("[PHONE]", text)


def redact(text: str, max_header_lines: int = 6) -> str:
    """Header lines become placeholders; the rest is redacted inline."""
    out = []
    in_header = True
    first = True
    for i, line in enumerate(text.splitlines()):
        stripped = line.strip()
        if in_header and (is_heading(stripped) or i >= max_header_lines):
            in_header = False
        # A long line before the first heading is a summary paragraph, not contact details.
        if in_header and stripped and len(stripped) <= 120:
            if first:
                out.append("[NAME]")
                first = False
                continue
            red = redact_inline(stripped)
            # Whatever is left on a contact line besides placeholders is a city, a name or a handle.
            kept = [p for p in PLACEHOLDERS if p in red]
            out.append(" · ".join(kept) if kept else "[CONTACT]")
            continue
        out.append(redact_inline(line))
    return "\n".join(out)
