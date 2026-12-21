import io

import pytest

from agent_runtime.career.extract import extract
from agent_runtime.career.parse import parse
from agent_runtime.career.redact import bind_vault, redact, redact_with_vault
from agent_runtime.career.render import Header, document, export_docx, export_pdf, readback
from agent_runtime.career.render.document import split_date
from agent_runtime.career.render.layout import LETTER, MARGIN, REGULAR, drawable, wrap

RESUME = """Alex Sample 陳大文
alex.sample@example.com | (416) 555-0100 | linkedin.com/in/alex-sample
12 Example Street, Toronto, ON M5V 2T6
SUMMARY
Backend developer with five years of experience building payment and reporting services in Python; comfortable owning a service from design to on-call.
EXPERIENCE
Software Developer, Example Corp — Toronto, ON    Jan 2023 – Present
• Built REST APIs in Python and Django serving 2 million requests per day for the claims team and kept the error rate under 0.1% through two seasonal peaks, see github.com/alex-sample/claims
• Responsible for deploying services to AWS with Docker
Data Analyst    Mar 2020 – Dec 2022
Sample Ltd, Vancouver, BC
• Wrote SQL reports in PostgreSQL that the finance team used for month-end close
• 为三个部门负责人每周汇报预算差异，并把报表制作时间从 6 小时缩短到 40 分钟；同时整理了中英文对照的数据字典，供新同事入职时使用。
EDUCATION
BSc Computer Science, Sample University    2016 – 2020
SKILLS
Languages: Python, TypeScript, SQL
AWARDS
Dean's List, 2018 and 2019
"""
B0 = "experience[2].entries[0].bullets[0]"
B1 = "experience[2].entries[0].bullets[1]"


@pytest.fixture(scope="module")
def parsed():
    redacted = redact_with_vault(RESUME)
    ir = parse(redacted.text)
    return ir, bind_vault(ir, redacted)


def test_contact_details_leave_the_text_and_come_back(parsed):
    ir, vault = parsed
    assert "alex" not in ir.text().lower() and "Example Street" not in str(ir.model_dump())
    assert vault.header[0] == "Alex Sample 陳大文" and len(vault.header) == 3
    assert vault.inline == {B0: ["github.com/alex-sample/claims"]}
    doc = document(ir, vault)
    text = "\n".join(t for _, t in doc.fields())
    assert "github.com/alex-sample/claims" in text and "[" not in text


@pytest.mark.parametrize("export", [export_pdf, export_docx])
def test_an_exported_file_reads_back_complete_and_in_order(parsed, export):
    out = export(document(*parsed))
    assert out.check.recovered == 1.0 and out.check.in_order and out.check.missing == []
    assert "[NAME]" not in out.check.text and "[LINK]" not in out.check.text


@pytest.mark.parametrize(("export", "name"), [(export_pdf, "cv.pdf"), (export_docx, "cv.docx")])
def test_an_exported_file_parses_back_into_the_same_resume(parsed, export, name):
    ir, vault = parsed
    again = parse(redact(extract(export(document(ir, vault)).data, name).text))
    assert [t for _, t in again.bullets()] == [t for _, t in ir.bullets()]
    assert [s.kind for s in again.sections] == [s.kind for s in ir.sections]


def test_accepted_lines_replace_and_hidden_lines_are_left_out(parsed):
    ir, vault = parsed
    doc = document(ir, vault, texts={B1: "Deployed services to AWS with Docker"}, hidden={B0})
    text = export_pdf(doc).check.text
    assert "Deployed services to AWS" in text and "Responsible for" not in text and "2 million" not in text


def test_the_member_can_correct_the_header(parsed):
    doc = document(*parsed, header=Header("Alex S. Sample", ("Toronto",)))
    text = export_docx(doc).check.text
    assert text.startswith("Alex S. Sample") and "555-0100" not in text


def test_a_layout_that_scrambles_the_order_is_noticed(parsed):
    """Two columns, as many résumé templates have: the reader goes across, not down."""
    from reportlab.pdfgen import canvas

    doc = document(*parsed)
    fields = [t for _, t in doc.fields()]
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, pagesize=LETTER)
    page.setFont(REGULAR, 7)
    half = len(fields) // 2
    for i in range(half):  # the second half of the résumé is drawn first, on the left
        page.drawString(300, 740 - i * 20, drawable(fields[i])[:60])
        page.drawString(40, 740 - i * 20, drawable(fields[half + i])[:60])
    page.save()
    check = readback(buffer.getvalue(), "cv.pdf", doc)
    assert not check.ok(0.98)
    assert not check.in_order or check.missing


def test_missing_lines_are_named(parsed):
    ir, vault = parsed
    data = export_pdf(document(ir, vault, hidden={B1})).data
    check = readback(data, "cv.pdf", document(ir, vault))
    assert check.missing == [B1] and check.recovered < 1


def test_long_resumes_break_across_pages(parsed):
    ir, vault = parsed
    ir = ir.model_copy(deep=True)
    entry = ir.sections[2].entries[0]
    entry.bullets = [b.model_copy(update={"text": f"{i} {b.text}"}) for i in range(40) for b in entry.bullets]
    out = export_pdf(document(ir, vault.model_copy(update={"inline": {}})))
    assert out.pages >= 3 and out.check.in_order and out.check.recovered == 1.0


def test_lines_break_at_words_and_between_chinese_characters():
    from agent_runtime.career.render.layout import fonts, width

    fonts()
    room = LETTER[0] - 2 * MARGIN
    text = "Automated 月度报表，并把制作时间从 6 小时缩短到 40 分钟，" * 6 + "extraordinarily-long-word" * 12
    rows = wrap(text, REGULAR, 10, room)
    assert "".join(rows).replace(" ", "") == text.replace(" ", "")
    assert all(width(r, REGULAR, 10) <= room + 11 for r in rows)
    assert not any(r[0] in "，。、；" for r in rows)


@pytest.mark.parametrize(
    ("heading", "expected"),
    [
        ("Developer, Acme Inc.    Mar 2021 - Present", ("Developer, Acme Inc.", "Mar 2021 - Present")),
        ("BSc, Sample University (2016 – 2020)", ("BSc, Sample University", "2016 – 2020")),
        ("Volunteer, 2019 Winter Festival", ("Volunteer, 2019 Winter Festival", "")),
        ("2016 - 2020", ("2016 - 2020", "")),
    ],
)
def test_dates_are_split_from_a_heading_only_at_its_end(heading, expected):
    assert split_date(heading) == expected


# -- reading uploads ---------------------------------------------------------------------------
def draw(rows):
    from reportlab.pdfgen import canvas

    from agent_runtime.career.render.layout import fonts

    fonts()
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, pagesize=LETTER)
    for i, (x, text) in enumerate(rows):
        page.setFont(REGULAR, 10)
        page.drawString(x, 740 - i * 14, text)
    page.save()
    return buffer.getvalue()


def test_a_wrapped_bullet_in_a_pdf_is_one_bullet():
    data = draw(
        [
            (54, "Alex Sample"),
            (54, "alex.sample@example.com"),
            (54, "EXPERIENCE"),
            (54, "Developer, Example Corp    2020 - 2023"),
            (54, "• Built REST APIs in Python and Django serving 2 million requests per day for the claims team in"),
            (62.6, "Toronto and kept the error rate low"),
            (54, "• Wrote notes"),
            (54, "Analyst, Sample Ltd    2018 - 2020"),
            (54, "• Prepared weekly reports for three department heads and answered questions about the budget"),
            (54, "EDUCATION"),
            (54, "BSc, Sample University"),
        ]
    )
    ir = parse(redact(extract(data, "cv.pdf").text))
    jobs = ir.sections[1].entries
    assert [len(e.bullets) for e in jobs] == [2, 1]
    assert jobs[0].bullets[0].text.endswith("claims team in Toronto and kept the error rate low")


def test_word_numbering_counts_as_a_bullet():
    import docx
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    d = docx.Document()
    for text in ("Alex Sample", "alex@example.com", "EXPERIENCE", "Developer, Example Corp  2020 - 2023"):
        d.add_paragraph(text)
    p = d.add_paragraph("Built REST APIs in Python and Django serving 2 million requests per day for the claims team")
    num = OxmlElement("w:numPr")
    for tag, value in (("w:ilvl", "0"), ("w:numId", "1")):
        el = OxmlElement(tag)
        el.set(qn("w:val"), value)
        num.append(el)
    p._p.get_or_add_pPr().append(num)
    d.add_paragraph("EDUCATION")
    d.add_paragraph("BSc Computer Science, Sample University  2016 - 2020, graduated with distinction in Toronto")
    buffer = io.BytesIO()
    d.save(buffer)
    ir = parse(redact(extract(buffer.getvalue(), "cv.docx").text))
    assert [b.text[:10] for b in ir.sections[1].entries[0].bullets] == ["Built REST"]


def test_the_name_is_removed_wherever_it_appears_and_long_contact_lines_too():
    long_line = "Alex Sample | alex.sample@example.com | (416) 555-0100 | " + "linkedin.com/in/alex | " * 5
    text = f"{long_line}\nEXPERIENCE\nDeveloper, Example Corp\n- Presented as Alex Sample at PyCon"
    redacted = redact_with_vault(text)
    assert "Alex" not in redacted.text and "555" not in redacted.text
    ir = parse(redacted.text)
    vault = bind_vault(ir, redacted)
    path, line = ir.bullets()[0]
    assert line == "Presented as [NAME] at PyCon" and vault.restore(path, line) == "Presented as Alex Sample at PyCon"
