"""Text from an uploaded résumé (PDF or DOCX), without hidden text.

PDF: read character by character with pdfminer.six (MIT) so text a reader cannot see is dropped
before anything else happens: white or near-white glyphs, glyphs smaller than MIN_FONT_SIZE, and
glyphs outside the page. Applicant-tracking tricks ("white-fonting" keywords) are a known way to
game screeners, and anything dropped is reported as a guardrail event.
A bullet that wraps onto a second line is one bullet: a line without a bullet mark that starts where the
bullet's text starts (a hanging indent) is joined to the line above.
DOCX: python-docx (MIT), paragraphs and table cells in order; runs that are hidden, white or tiny
are dropped the same way. A paragraph is a bullet when its style is a list style or it carries numbering.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

MIN_FONT_SIZE = 4.0  # points
MAX_CHARS = 30_000
_MARK = re.compile(r"^\s*(?:[•●▪◦‣∙·○■–—*-]|\d+[.)])\s*")


class ExtractionError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class _Line:
    """One visible line of a PDF page. x is its left edge; text_x is where the text after a bullet mark starts."""

    text: str
    x: float
    text_x: float
    top: float
    bottom: float

    @property
    def height(self) -> float:
        return max(self.top - self.bottom, 1.0)


def _join_wrapped(lines: list[_Line]) -> list[str]:
    """Join the continuation lines of a wrapped bullet. The indent decides: an entry heading starts at the
    margin, left of the bullet's text, while a continuation starts under that text."""
    out: list[str] = []
    bullet: _Line | None = None  # the bullet being continued, with its last line's position
    for line in lines:
        marked = bool(_MARK.match(line.text)) and line.text_x > line.x
        if bullet is not None and not marked:
            hangs = abs(line.x - bullet.text_x) <= 3.0 and bullet.text_x - bullet.x > 3.0
            gap = bullet.bottom - line.top
            if hangs and -0.5 * line.height <= gap <= 0.9 * line.height:
                out[-1] = _glue(out[-1], line.text)
                bullet.bottom = line.bottom
                continue
        out.append(line.text)
        bullet = line if marked else None
    return out


def _glue(first: str, second: str) -> str:
    if first.endswith("-") and first[-2:-1].isalpha() and second[:1].islower():
        return first + second  # "full-" + "stack": a hyphenated word broken at its hyphen
    cjk = re.compile(r"[\u3000-\u9fff\uff00-\uffef]")
    return first + second if cjk.match(first[-1:]) and cjk.match(second[:1]) else f"{first} {second}"


@dataclass
class Extracted:
    text: str
    hidden_chars: int = 0
    events: list[dict] = field(default_factory=list)


def _near_white(color: object) -> bool:
    """pdfminer colours are gray (one number), RGB (three) or CMYK (four), each 0..1."""
    if color is None:
        return False
    vals = color if isinstance(color, (list, tuple)) else (color,)
    try:
        nums = [float(v) for v in vals]
    except (TypeError, ValueError):
        return False
    if len(nums) == 1:
        return nums[0] >= 0.95
    if len(nums) == 3:
        return min(nums) >= 0.95
    if len(nums) == 4:  # CMYK: white is no ink at all
        return max(nums) <= 0.05
    return False


def _placed(text: str, chars: list) -> _Line:  # type: ignore[type-arg]
    ink = [c for c in chars if c.get_text().strip()]
    mark = _MARK.match(text)
    after = len(mark.group(0).replace(" ", "").replace("\t", "")) if mark else 0
    body = ink[after:] or ink
    return _Line(
        text=text,
        x=ink[0].x0,
        text_x=body[0].x0,
        top=max(c.y1 for c in ink),
        bottom=min(c.y0 for c in ink),
    )


def extract_pdf(data: bytes) -> Extracted:
    from pdfminer.high_level import extract_pages
    from pdfminer.layout import LAParams, LTChar, LTTextContainer, LTTextLine
    from pdfminer.pdfdocument import PDFEncryptionError, PDFPasswordIncorrect
    from pdfminer.pdfparser import PDFSyntaxError

    lines: list[str] = []
    hidden = 0
    try:
        for page in extract_pages(io.BytesIO(data), laparams=LAParams()):
            x0, y0, x1, y1 = page.bbox
            page_lines: list[_Line] = []
            for element in page:
                if not isinstance(element, LTTextContainer):
                    continue
                for line in element:
                    if not isinstance(line, LTTextLine):
                        continue
                    kept = []
                    chars: list[LTChar] = []
                    for ch in line:
                        if not isinstance(ch, LTChar):
                            kept.append(ch.get_text())
                            continue
                        invisible = (
                            ch.size < MIN_FONT_SIZE
                            or _near_white(getattr(ch.graphicstate, "ncolor", None))
                            or ch.x1 < x0
                            or ch.x0 > x1
                            or ch.y1 < y0
                            or ch.y0 > y1
                        )
                        if invisible:
                            hidden += 1
                        else:
                            kept.append(ch.get_text())
                            chars.append(ch)
                    text = "".join(kept).strip()
                    if text:
                        page_lines.append(_placed(text, chars))
            lines.extend(_join_wrapped(page_lines))
    except (PDFEncryptionError, PDFPasswordIncorrect) as exc:
        raise ExtractionError("encrypted", "This PDF is password-protected. Upload an unprotected copy.") from exc
    except PDFSyntaxError as exc:
        raise ExtractionError("unreadable", "This PDF could not be read.") from exc
    text = "\n".join(lines)
    if len(text.strip()) < 200:
        raise ExtractionError(
            "no_text", "We couldn't find text in this PDF. If it is a scan, upload the original Word or PDF file."
        )
    return _done(text, hidden)


def extract_docx(data: bytes) -> Extracted:
    import docx
    from docx.shared import RGBColor

    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:  # python-docx raises several types for broken packages
        raise ExtractionError("unreadable", "This Word file could not be read.") from exc
    hidden = 0

    def visible_text(paragraph) -> str:  # type: ignore[no-untyped-def]
        nonlocal hidden
        out = []
        for run in paragraph.runs:
            font = run.font
            color = font.color.rgb if font.color is not None and font.color.type is not None else None
            tiny = font.size is not None and font.size.pt < MIN_FONT_SIZE
            white = isinstance(color, RGBColor) and min(color) >= 242
            if font.hidden or tiny or white:
                hidden += len(run.text)
                continue
            out.append(run.text)
        return "".join(out)

    def is_bullet(paragraph) -> bool:  # type: ignore[no-untyped-def]
        # Word stores a bullet either as a list style or as numbering set on an ordinary paragraph
        style = paragraph.style
        while style is not None:
            if "List" in (style.name or "") and "Paragraph" not in (style.name or ""):
                return True
            if style.element.pPr is not None and style.element.pPr.numPr is not None:
                return True
            style = style.base_style
        own = paragraph._p.pPr
        return own is not None and own.numPr is not None

    lines: list[str] = []

    def add(paragraph) -> None:  # type: ignore[no-untyped-def]
        text = visible_text(paragraph).strip()
        if text:
            marked = is_bullet(paragraph) and not _MARK.match(text)
            lines.extend(("• " if marked and i == 0 else "") + t for i, t in enumerate(_soft_lines(text)))

    for block in document.iter_inner_content():
        if hasattr(block, "rows"):
            seen = set()  # a merged cell is listed once per column it spans
            for row in block.rows:
                for cell in row.cells:
                    if cell._tc in seen:
                        continue
                    seen.add(cell._tc)
                    for paragraph in cell.paragraphs:
                        add(paragraph)
        else:
            add(block)
    text = "\n".join(lines)
    if len(text.strip()) < 200:
        raise ExtractionError("no_text", "We couldn't find enough text in this Word file.")
    return _done(text, hidden)


def _soft_lines(text: str) -> list[str]:
    """A paragraph with line breaks (Shift+Enter) holds several lines, such as a job title over an employer."""
    return [t.strip() for t in text.split("\n") if t.strip()]


def _done(text: str, hidden: int) -> Extracted:
    events = []
    if hidden:
        events.append({"type": "guardrail", "rule": "hidden_text", "chars": hidden})
    if len(text) > MAX_CHARS:
        events.append({"type": "guardrail", "rule": "truncated", "chars": len(text) - MAX_CHARS})
        text = text[:MAX_CHARS]
    return Extracted(text=text, hidden_chars=hidden, events=events)


def extract(data: bytes, filename: str) -> Extracted:
    name = filename.lower()
    if name.endswith(".pdf"):
        return extract_pdf(data)
    if name.endswith(".docx"):
        return extract_docx(data)
    raise ExtractionError("unsupported", "Upload a PDF or Word (.docx) file.")
