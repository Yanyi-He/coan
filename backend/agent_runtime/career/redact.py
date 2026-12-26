"""Remove contact details before any text reaches a model.

The header of a résumé (its first lines, before the first section heading) holds the name,
phone, email, address and personal links. Those lines are replaced with placeholders; anywhere
else in the document, emails, phone numbers, URLs and postal codes are replaced inline. Age, marital
status and other details that do not belong on a Canadian résumé are taken out for good (personal.py).

What was removed goes into a `Vault`: the header lines as written, and for every placeholder in the body
the text it stands for, keyed by the path of the line that holds it. The host encrypts the vault and hands
it only to the export (render/), which puts the details back; no model call ever receives it.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from . import personal
from .parse import HEADER_LINE_MAX, is_heading
from .schemas import ResumeIR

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


_TOKEN = re.compile(r"\[(?:NAME|EMAIL|PHONE|LINK|ADDRESS|CONTACT)\]")
_RULES = ((EMAIL, "[EMAIL]"), (URL, "[LINK]"), (POSTAL_CA, "[ADDRESS]"), (STREET, "[ADDRESS]"), (PHONE, "[PHONE]"))


class Vault(BaseModel):
    """Contact details taken out of a résumé. Encrypted at rest by the host; never sent to a model."""

    header: list[str] = Field(default_factory=list)  # the lines above the first section, as written
    inline: dict[str, list[str]] = Field(default_factory=dict)  # path of a line -> what its placeholders replaced

    def restore(self, path: str, text: str) -> str:
        """Put the removed details back into one line, in order. A placeholder with nothing to show is dropped."""
        originals = iter(self.inline.get(path, []))
        out = _TOKEN.sub(lambda _: next(originals, ""), text)
        return re.sub(r"[ \t]{2,}(?=\S)", lambda m: m.group(0) if "[" not in text else " ", out).strip()


@dataclass
class Redacted:
    text: str
    header: list[str] = field(default_factory=list)
    inline: list[str] = field(default_factory=list)  # in document order; bind_vault gives each one its line
    personal: list[personal.Kind] = field(default_factory=list)  # kinds of personal details taken out


_NAME = re.compile(r"[A-Z][\w'’.-]*(?: [A-Z][\w'’.-]*){1,3}|[\u4e00-\u9fff]{2,4}")
_NOT_A_NAME = re.compile(r"r[eé]sum[eé]|curriculum|vitae|\bcv\b|简历|履历", re.I)


def _name_rule(first_line: str) -> tuple[re.Pattern[str], str] | None:
    """The member's name, taken from the first line, so that it can also be removed further down."""
    name = re.split(r"[|·•,\t]|\s{2,}", first_line.strip())[0].strip()
    if not _NAME.fullmatch(name.title() if name.isupper() else name) or _NOT_A_NAME.search(name):
        return None
    return re.compile(rf"(?<![\w-]){re.escape(name)}(?![\w-])", re.I), "[NAME]"


def _redact_line(text: str, extra: tuple[re.Pattern[str], str] | None = None) -> tuple[str, list[str]]:
    """The line with contact details replaced, and what each placeholder replaced, left to right."""
    found: list[str] = []
    for pattern, token in (*_RULES, extra) if extra else _RULES:
        # Each rule sees the placeholders of the rules before it; none of the patterns matches a placeholder.
        def take(m: re.Match[str], token: str = token) -> str:
            found.append(m.group(0))
            return f"\x00{len(found) - 1}\x00{token}"

        text = pattern.sub(take, text)
    order = [int(i) for i in re.findall(r"\x00(\d+)\x00", text)]
    return re.sub(r"\x00\d+\x00", "", text), [found[i] for i in order]


def redact_inline(text: str) -> str:
    return _redact_line(text)[0]


def _has_contact(line: str) -> bool:
    return bool(EMAIL.search(line) or PHONE.search(line))


def redact_with_vault(text: str, max_header_lines: int = 6) -> Redacted:
    """Header lines become placeholders; the rest is redacted inline."""
    out: list[str] = []
    result = Redacted("")
    above_sections = first = True
    name = None
    for line in text.splitlines():
        line, kinds = personal.strip(line, bare=above_sections)
        result.personal += [k for k in kinds if k not in result.personal]
        stripped = line.strip()
        if (kinds and not stripped) or (above_sections and personal.TITLE.fullmatch(stripped.rstrip(":："))):
            continue
        if is_heading(stripped):
            above_sections = False
        elif len(stripped) > HEADER_LINE_MAX and not (above_sections and _has_contact(stripped)):
            # A long line before the first heading is a summary paragraph, not contact details, and so is
            # everything after it: the parser reads those lines as the summary.
            above_sections = False
        if above_sections:
            if not stripped:
                continue
            result.header.append(stripped)
            # Limit the placeholder lines sent to the model, never the protection. Blank lines
            # or details already removed must not let a name fall through to the body.
            if len(result.header) > max_header_lines:
                continue
            if first:
                name = _name_rule(stripped)
                out.append("[NAME]")
                first = False
                continue
            red = redact_inline(stripped)
            # Whatever is left on a contact line besides placeholders is a city, a name or a handle.
            kept = [p for p in PLACEHOLDERS if p in red]
            out.append(" · ".join(kept) if kept else "[CONTACT]")
            continue
        red, found = _redact_line(line, name)
        result.inline.extend(found)
        out.append(red)
    result.text = "\n".join(out)
    return result


def redact(text: str, max_header_lines: int = 6) -> str:
    return redact_with_vault(text, max_header_lines).text


def lines_with_paths(ir: ResumeIR) -> Iterator[tuple[str, str]]:
    """Every line of the body in document order with its path, headings and employers included."""
    for si, s in enumerate(ir.sections):
        if s.kind == "header":
            continue
        yield f"{s.kind}[{si}].title", s.title
        for ei, e in enumerate(s.entries):
            base = f"{s.kind}[{si}].entries[{ei}]"
            yield f"{base}.heading", e.heading
            yield f"{base}.org", e.org
            for bi, b in enumerate(e.bullets):
                yield f"{base}.bullets[{bi}]", b.text


def bind_vault(ir: ResumeIR, redacted: Redacted) -> Vault:
    """Give every detail removed from the body the path of the line it came from. The parser keeps the lines
    in document order, so walking both in step is enough."""
    removed = iter(redacted.inline)
    inline: dict[str, list[str]] = {}
    for path, text in lines_with_paths(ir):
        here = [next(removed, "") for _ in _TOKEN.findall(text)]
        if here:
            inline[path] = here
    return Vault(header=redacted.header, inline=inline)
