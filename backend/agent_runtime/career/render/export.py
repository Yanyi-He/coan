"""PDF and DOCX files of a résumé, each checked by reading it back before it is handed over."""

from __future__ import annotations

import io
from dataclasses import dataclass

from .document import Document
from .layout import MUTED, Page, Style
from .readback import Readback, readback

THRESHOLD = 0.98  # share of fields a hiring system must find in the file
TITLE = "Résumé"

NAME = Style(17, 22, bold=True)
CONTACT = Style(9.5, 13, color=MUTED)
SECTION = Style(11, 15, bold=True, before=10)
HEADING = Style(10.5, 14, bold=True, before=5)
DATES = Style(9.5, 14, color=MUTED)
ORG = Style(10, 13.5, color=MUTED)
BODY = Style(10, 13.6)
BULLET = Style(10, 13.6, before=1.2, indent=13)


class ExportFailed(RuntimeError):
    def __init__(self, check: Readback) -> None:
        super().__init__(f"only {check.recovered:.0%} of the fields could be read back")
        self.check = check


@dataclass(frozen=True)
class Exported:
    data: bytes
    pages: int
    check: Readback


def _draw(doc: Document, *, plain: bool) -> Page:
    page = Page(TITLE)
    page.paragraph(doc.header.name, NAME)
    for line in doc.header.lines:
        page.paragraph(line, CONTACT)
    for part in doc.parts:
        if part.title:
            page.paragraph(part.title, SECTION, keep=30)
            page.y -= 1
            page.rule()
            page.y -= 4
        for block in part.blocks:
            keep = BULLET.lead * 2 if block.lines else 0
            if plain:  # every field on a line of its own
                for text, style in ((block.heading, HEADING), (block.date, DATES)):
                    page.paragraph(text, style, keep=keep)
            else:
                page.runs([(block.heading, HEADING), (block.date, DATES)], keep=keep)
            page.paragraph(block.org, ORG, keep=keep)
            for _, text in block.lines:
                if part.bulleted:
                    page.bullet(text, BULLET)
                else:
                    page.paragraph(text, BODY)
    return page


def pages(doc: Document) -> int:
    """How many pages the résumé takes, measured with the real fonts."""
    return _draw(doc, plain=False).count


def export_pdf(doc: Document) -> Exported:
    """Draw, read back, and fall back to a plainer layout if fields went missing or changed order."""
    check = Readback(0, [], False)
    for plain in (False, True):
        page = _draw(doc, plain=plain)
        data = page.finish()
        check = readback(data, "resume.pdf", doc)
        if check.ok(THRESHOLD):
            return Exported(data, page.count, check)
    raise ExportFailed(check)


def export_docx(doc: Document) -> Exported:
    import docx
    from docx.enum.text import WD_LINE_SPACING
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor

    out = docx.Document()
    out.core_properties.author = ""
    out.core_properties.title = TITLE
    out.core_properties.comments = ""
    section = out.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.left_margin = section.right_margin = Inches(0.75)
    section.top_margin = section.bottom_margin = Inches(0.75)

    def font(style, size: float, *, bold: bool = False, muted: bool = False) -> None:  # type: ignore[no-untyped-def]
        style.font.name, style.font.size, style.font.bold = "Calibri", Pt(size), bold
        style.font.italic = False
        style.font.color.rgb = RGBColor(0x4D, 0x57, 0x6B) if muted else RGBColor(0x0A, 0x0F, 0x1F)
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            if fonts.get(qn(attr)) is not None:
                del fonts.attrib[qn(attr)]
        fonts.set(qn("w:hAnsi"), "Calibri")
        fonts.set(qn("w:eastAsia"), "Microsoft YaHei")

    def spacing(paragraph, before: float = 0, after: float = 0, keep: bool = False) -> None:  # type: ignore[no-untyped-def]
        fmt = paragraph.paragraph_format
        fmt.space_before, fmt.space_after, fmt.keep_with_next = Pt(before), Pt(after), keep
        fmt.line_spacing_rule = WD_LINE_SPACING.SINGLE

    font(out.styles["Normal"], 10.5)
    font(out.styles["List Bullet"], 10.5)
    font(out.styles["Title"], 18, bold=True)
    font(out.styles["Heading 1"], 12, bold=True)
    border = out.styles["Title"].element.pPr.find(qn("w:pBdr"))
    if border is not None:
        out.styles["Title"].element.pPr.remove(border)

    def muted(paragraph, text: str) -> None:  # type: ignore[no-untyped-def]
        run = paragraph.add_run(text)
        run.font.color.rgb = RGBColor(0x4D, 0x57, 0x6B)

    if doc.header.name:
        spacing(out.add_paragraph(doc.header.name, style="Title"), after=2)
    for line in doc.header.lines:
        p = out.add_paragraph()
        muted(p, line)
        spacing(p)
    for part in doc.parts:
        if part.title:
            spacing(out.add_paragraph(part.title, style="Heading 1"), before=12, after=3, keep=True)
        for block in part.blocks:
            if block.heading or block.date:
                p = out.add_paragraph()
                if block.heading:
                    p.add_run(block.heading).bold = True
                if block.date:
                    muted(p, ("  " if block.heading else "") + block.date)
                spacing(p, before=6, keep=bool(block.lines or block.org))
            if block.org:
                p = out.add_paragraph()
                muted(p, block.org)
                spacing(p, keep=bool(block.lines))
            for _, text in block.lines:
                p = out.add_paragraph(text, style="List Bullet" if part.bulleted else "Normal")
                spacing(p, after=1.5)
    buffer = io.BytesIO()
    out.save(buffer)
    data = buffer.getvalue()
    check = readback(data, "resume.docx", doc)
    if not check.ok(THRESHOLD):
        raise ExportFailed(check)
    return Exported(data, 0, check)
