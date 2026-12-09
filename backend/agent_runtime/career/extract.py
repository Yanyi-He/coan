"""Text from an uploaded résumé (PDF or DOCX), without hidden text.

PDF: read character by character with pdfminer.six (MIT) so text a reader cannot see is dropped
before anything else happens: white or near-white glyphs, glyphs smaller than MIN_FONT_SIZE, and
glyphs outside the page. Applicant-tracking tricks ("white-fonting" keywords) are a known way to
game screeners, and anything dropped is reported as a guardrail event.
DOCX: python-docx (MIT), paragraphs and table cells in order; runs that are hidden, white or tiny
are dropped the same way.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field

MIN_FONT_SIZE = 4.0  # points
MAX_CHARS = 30_000


class ExtractionError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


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
            for element in page:
                if not isinstance(element, LTTextContainer):
                    continue
                for line in element:
                    if not isinstance(line, LTTextLine):
                        continue
                    kept = []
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
                    text = "".join(kept).strip()
                    if text:
                        lines.append(text)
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

    lines = []
    for paragraph in document.paragraphs:
        text = visible_text(paragraph).strip()
        if text:
            prefix = "• " if (paragraph.style is not None and "List" in (paragraph.style.name or "")) else ""
            lines.append(prefix + text)
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    text = visible_text(paragraph).strip()
                    if text:
                        lines.append(text)
    text = "\n".join(lines)
    if len(text.strip()) < 200:
        raise ExtractionError("no_text", "We couldn't find enough text in this Word file.")
    return _done(text, hidden)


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
