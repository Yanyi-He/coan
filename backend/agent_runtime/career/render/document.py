"""What goes on the page: the résumé with the accepted lines in place, hidden lines left out and contact
details put back. Everything here is plain data; the PDF and DOCX writers only draw it."""

from __future__ import annotations

import re
from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass, field

from ..parse import DATE
from ..redact import Vault
from ..schemas import ResumeIR

BULLETED = ("experience", "projects", "education", "other")
_TRAILING_DATE = re.compile(rf"^(?P<head>.*?)[\s|·,–—-]*\(?(?P<date>{DATE.pattern})\)?\s*$", re.I)


@dataclass(frozen=True)
class Header:
    name: str = ""
    lines: tuple[str, ...] = ()


@dataclass
class Block:
    """One job, school or project. `path` is the entry's path in the résumé."""

    path: str
    heading: str = ""
    date: str = ""
    org: str = ""
    lines: list[tuple[str, str]] = field(default_factory=list)  # (path, text)


@dataclass
class Part:
    path: str
    title: str
    bulleted: bool
    blocks: list[Block]


@dataclass
class Document:
    header: Header
    parts: list[Part]

    def fields(self) -> Iterator[tuple[str, str]]:
        """Every field in reading order: (path, text). The read-back looks for each of them, in this order."""
        if self.header.name:
            yield "header.name", self.header.name
        for i, line in enumerate(self.header.lines):
            yield f"header.lines[{i}]", line
        for part in self.parts:
            if part.title:
                yield f"{part.path}.title", part.title
            for block in part.blocks:
                if block.heading:
                    yield f"{block.path}.heading", block.heading
                if block.date:
                    yield f"{block.path}.date", block.date
                if block.org:
                    yield f"{block.path}.org", block.org
                yield from block.lines


def split_date(heading: str) -> tuple[str, str]:
    """("Developer, Acme Inc.", "Mar 2021 - Present") from a heading that ends in its dates."""
    m = _TRAILING_DATE.match(heading.strip())
    if not m or not m.group("head").strip():
        return re.sub(r"\s{2,}|\t", "  ", heading).strip(), ""
    return re.sub(r"\s{2,}|\t", "  ", m.group("head")).strip(), re.sub(r"\s+", " ", m.group("date")).strip()


def _tidy(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def document(
    ir: ResumeIR,
    vault: Vault | None = None,
    *,
    texts: Mapping[str, str] | None = None,
    hidden: Collection[str] = (),
    header: Header | None = None,
) -> Document:
    """`header` overrides the lines from the vault: the member can correct them before exporting."""
    vault = vault or Vault()
    texts = texts or {}
    if header is None:
        header = Header(vault.header[0], tuple(vault.header[1:])) if vault.header else Header()
    parts = []
    for si, s in enumerate(ir.sections):
        if s.kind == "header":
            continue
        base = f"{s.kind}[{si}]"
        blocks = []
        for ei, e in enumerate(s.entries):
            path = f"{base}.entries[{ei}]"
            heading, date = split_date(vault.restore(f"{path}.heading", e.heading))
            org = vault.restore(f"{path}.org", e.org)
            if not date and org:
                org, date = split_date(org)
            block = Block(path, heading, date, _tidy(org))
            for bi, b in enumerate(e.bullets):
                bullet = f"{path}.bullets[{bi}]"
                if bullet in hidden:
                    continue
                text = _tidy(vault.restore(bullet, texts.get(bullet, b.text)))
                if text:
                    block.lines.append((bullet, text))
            if block.heading or block.org or block.lines:
                blocks.append(block)
        if blocks or s.title:
            parts.append(Part(base, _tidy(s.title), s.kind in BULLETED, blocks))
    return Document(header, parts)
