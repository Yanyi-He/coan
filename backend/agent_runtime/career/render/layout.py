"""A small one-column page layout on reportlab's canvas.

Written here rather than with reportlab's paragraphs because résumés mix English and Chinese in one line:
lines break at spaces for Latin words and between any two Chinese characters, never inside a word, and never
before closing punctuation. Text is drawn strictly top to bottom, left to right, one line at a time, so the
order in the file is the reading order that hiring systems extract.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

FONT_DIR = Path(__file__).parent / "fonts"
REGULAR, BOLD = "COAN-Regular", "COAN-Bold"
LETTER = (612.0, 792.0)  # Canada uses US Letter
MARGIN = 54.0
INK, MUTED, RULE = (0.04, 0.06, 0.12), (0.30, 0.34, 0.42), (0.78, 0.81, 0.86)

_CJK = r"\u3000-\u9fff\uf900-\ufaff\uff00-\uffef"
_PIECE = re.compile(rf"[{_CJK}]|[^\s{_CJK}]+|\s+")
_NO_START = set("，。、；：！？）》」』”’％%,.;:!?)]}")
_NO_END = set("（《「『“‘([{")


@lru_cache(maxsize=1)
def fonts() -> tuple[frozenset[int], frozenset[int]]:
    """Register the fonts once per process; returns the characters each one can draw."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    covered = []
    for name, file in ((REGULAR, "NotoSansSC-Regular.ttf"), (BOLD, "NotoSansSC-Bold.ttf")):
        font = TTFont(name, str(FONT_DIR / file))
        pdfmetrics.registerFont(font)
        covered.append(frozenset(font.face.charToGlyph))
    return covered[0], covered[1]


def drawable(text: str) -> str:
    """Drop what no font here can draw (emoji, private-use icons), so the file holds no empty boxes."""
    regular, _ = fonts()
    text = text.replace("\u00ad", "").replace("\t", " ")
    return "".join(c for c in text if ord(c) in regular or c == " ")


def face(text: str, bold: bool) -> str:
    """The bold font covers common characters only; a line with a rare one is drawn in the regular font."""
    _, heavy = fonts()
    return BOLD if bold and all(ord(c) in heavy for c in text) else REGULAR


def width(text: str, font: str, size: float) -> float:
    from reportlab.pdfbase import pdfmetrics

    return pdfmetrics.stringWidth(text, font, size)


def wrap(text: str, font: str, size: float, room: float, first: float | None = None) -> list[str]:
    """Break `text` into lines no wider than `room` (`first` for the first line)."""
    limit = room if first is None else first
    lines: list[str] = []
    line = ""

    def cut_long(line: str, limit: float) -> tuple[str, float]:
        """One word wider than the column (a long address): cut it where the column ends."""
        while width(line.rstrip(), font, size) > limit and len(line) > 1:
            cut = next(i for i in range(len(line), 0, -1) if width(line[:i], font, size) <= limit or i == 1)
            lines.append(line[:cut])
            line, limit = line[cut:], room
        return line, limit

    for piece in _PIECE.findall(text):
        if not line.strip() or width(line + piece.rstrip(), font, size) <= limit:
            line, limit = cut_long((line + piece).lstrip(), limit)
            continue
        if piece in _NO_START:
            line += piece  # punctuation may hang a little rather than open the next line
            continue
        carry = ""
        while line and line[-1] in _NO_END:
            carry, line = line[-1] + carry, line[:-1]
        lines.append(line.rstrip())
        line, limit = cut_long(carry + piece.lstrip(), room)
    if line.strip():
        lines.append(line.rstrip())
    return lines or [""]


@dataclass
class Style:
    size: float
    lead: float
    bold: bool = False
    color: tuple[float, float, float] = INK
    before: float = 0.0
    after: float = 0.0
    indent: float = 0.0


class Page:
    """Draws lines down the page and starts a new one when the next block does not fit."""

    def __init__(self, title: str) -> None:
        from reportlab.pdfgen import canvas

        fonts()
        self.buffer = io.BytesIO()
        self.canvas = canvas.Canvas(self.buffer, pagesize=LETTER, invariant=1)
        self.canvas.setTitle(title)
        self.canvas.setAuthor("")
        self.canvas.setCreator("COAN")
        self.width, self.height = LETTER
        self.room = self.width - 2 * MARGIN
        self.y = self.height - MARGIN
        self.count = 1

    def need(self, height: float) -> None:
        if self.y - height < MARGIN and self.y < self.height - MARGIN:
            self.canvas.showPage()
            self.count += 1
            self.y = self.height - MARGIN

    def space(self, height: float) -> None:
        if self.y < self.height - MARGIN:  # never at the top of a page
            self.y -= height

    def line(self, x: float, text: str, style: Style) -> None:
        font = face(text, style.bold)
        self.canvas.setFillColorRGB(*style.color)
        self.canvas.setFont(font, style.size)
        self.canvas.drawString(x, self.y - style.size, text)

    def paragraph(self, text: str, style: Style, *, keep: float = 0.0) -> None:
        """`keep`: extra height that must fit below, so that a heading never stands alone at the foot of a page."""
        text = drawable(text).strip()
        if not text:
            return
        self.space(style.before)
        rows = wrap(text, face(text, style.bold), style.size, self.room - style.indent)
        self.need(min(len(rows), 2) * style.lead + keep)
        for row in rows:
            self.need(style.lead)
            self.line(MARGIN + style.indent, row, style)
            self.y -= style.lead
        self.y -= style.after

    def bullet(self, text: str, style: Style) -> None:
        text = drawable(text).strip()
        if not text:
            return
        self.space(style.before)
        rows = wrap(text, face(text, style.bold), style.size, self.room - style.indent)
        self.need(min(len(rows), 2) * style.lead)
        for i, row in enumerate(rows):
            self.need(style.lead)
            if i == 0:
                self.line(MARGIN + style.indent - 11, "•", replace(style, size=style.size + 3))
            self.line(MARGIN + style.indent, row, style)
            self.y -= style.lead
        self.y -= style.after

    def runs(self, parts: list[tuple[str, Style]], *, keep: float = 0.0) -> None:
        """Several styles on one line, such as a bold job title and its dates; wraps to separate lines if needed."""
        parts = [(drawable(t).strip(), s) for t, s in parts]
        parts = [(t, s) for t, s in parts if t]
        if not parts:
            return
        lead = max(s.lead for _, s in parts)
        self.space(parts[0][1].before)
        gap = "  "
        total = sum(width(t, face(t, s.bold), s.size) for t, s in parts) + sum(
            width(gap, REGULAR, s.size) for _, s in parts[1:]
        )
        if total > self.room:
            for i, (t, s) in enumerate(parts):
                self.paragraph(t, Style(s.size, s.lead, s.bold, s.color), keep=keep if i == len(parts) - 1 else lead)
            return
        self.need(lead + keep)
        x = MARGIN
        for i, (t, s) in enumerate(parts):
            if i:
                x += width(gap, REGULAR, s.size)
            self.line(x, t, s)
            x += width(t, face(t, s.bold), s.size)
        self.y -= lead

    def rule(self) -> None:
        self.canvas.setStrokeColorRGB(*RULE)
        self.canvas.setLineWidth(0.6)
        self.canvas.line(MARGIN, self.y, self.width - MARGIN, self.y)

    def finish(self) -> bytes:
        self.canvas.save()
        return self.buffer.getvalue()
