from __future__ import annotations

import io

import pytest
from docx import Document
from docx.shared import Pt, RGBColor

from agent_runtime.career.extract import ExtractionError, extract

from .conftest import make_pdf

VISIBLE = [
    "Experience",
    "Software Developer, Example Corp 2021 - 2024",
    "- Built reporting dashboards used by the operations team every morning",
    "- Reduced manual data entry by automating the weekly import of supplier invoices",
    "- Trained four new hires on the ticketing system and the internal style guide",
]


def test_pdf_drops_white_tiny_and_offpage_text():
    runs = [(line, 11, "0 g", 700 - i * 20) for i, line in enumerate(VISIBLE)]
    runs += [
        ("KUBERNETES KAFKA GOLANG", 11, "1 1 1 rg", 500),  # white
        ("TERRAFORM", 2, "0 g", 480),  # 2 pt
        ("SNOWFLAKE", 11, "0 g", 900),  # above the page
    ]
    out = extract(make_pdf(runs), "cv.pdf")
    assert "Built reporting dashboards" in out.text
    for hidden in ("KUBERNETES", "TERRAFORM", "SNOWFLAKE"):
        assert hidden not in out.text
    assert out.hidden_chars >= len("KUBERNETES KAFKA GOLANG") + len("TERRAFORM")
    assert any(e["rule"] == "hidden_text" for e in out.events)


def test_pdf_with_too_little_text_is_rejected():
    with pytest.raises(ExtractionError) as exc:
        extract(make_pdf([("Hello", 11, "0 g", 700)]), "cv.pdf")
    assert exc.value.code == "no_text"


def test_docx_drops_hidden_white_and_tiny_runs_and_keeps_tables():
    doc = Document()
    for line in VISIBLE:
        doc.add_paragraph(line)
    p = doc.add_paragraph()
    p.add_run("HIDDENWORD").font.hidden = True
    white = p.add_run(" WHITEWORD")
    white.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    p.add_run(" TINYWORD").font.size = Pt(1)
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Python"
    table.cell(0, 1).text = "PostgreSQL"
    buf = io.BytesIO()
    doc.save(buf)

    out = extract(buf.getvalue(), "cv.docx")
    assert "Reduced manual data entry" in out.text
    assert "Python" in out.text and "PostgreSQL" in out.text
    for hidden in ("HIDDENWORD", "WHITEWORD", "TINYWORD"):
        assert hidden not in out.text
    assert out.hidden_chars > 0


def test_other_types_are_rejected():
    with pytest.raises(ExtractionError) as exc:
        extract(b"plain", "cv.txt")
    assert exc.value.code == "unsupported"
