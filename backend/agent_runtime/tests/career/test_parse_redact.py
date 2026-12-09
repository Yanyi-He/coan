from __future__ import annotations

from agent_runtime.career.parse import bullet_at, parse
from agent_runtime.career.redact import redact, redact_inline


def test_header_is_redacted_and_kept_out_of_bullets(resume_text):
    text = redact(resume_text)
    assert "Alex Sample" not in text
    assert "alex.sample@example.com" not in text
    assert "555-0100" not in text
    assert "linkedin.com" not in text
    assert "M5V 2T6" not in text and "12 Example Street" not in text
    assert text.splitlines()[0] == "[NAME]"

    ir = parse(text)
    assert ir.sections[0].kind == "header"
    assert all(not p.startswith("header") for p, _ in ir.bullets())


def test_inline_contact_details_in_the_body_are_redacted():
    out = redact_inline("Email me at a.b@example.org or call 647-555-0199, see https://example.org/me")
    assert "[EMAIL]" in out and "[PHONE]" in out and "[LINK]" in out
    assert "example.org/me" not in out


def test_sections_entries_and_bullet_paths(resume_text):
    ir = parse(redact(resume_text))
    kinds = [s.kind for s in ir.sections]
    assert kinds == ["header", "experience", "education", "skills"]
    exp = ir.sections[1]
    assert len(exp.entries) == 2
    assert exp.entries[0].start.startswith("Jan 2023")
    assert len(exp.entries[0].bullets) == 3
    path = "experience[1].entries[1].bullets[1]"
    assert bullet_at(ir, path) == "Reported weekly to three department heads on budget variance"
    assert bullet_at(ir, "experience[9].entries[0].bullets[0]") is None


def test_chinese_headings_are_recognised():
    ir = parse(
        "张三\n工作经历\n软件工程师，示例公司 2021 - 2024\n• 负责后端接口开发\n教育背景\n示例大学 计算机 2015 - 2019\n技能\nPython, SQL\n"
    )
    assert [s.kind for s in ir.sections] == ["header", "experience", "education", "skills"]


def test_a_long_first_line_starts_an_untitled_summary():
    long_line = "Operations coordinator with eight years of experience in logistics, scheduling and vendor management across two countries."
    ir = parse(f"{long_line}\nEXPERIENCE\nCoordinator, Example Inc 2019 - 2024\n- Scheduled 40 deliveries a day\n")
    assert ir.sections[0].kind == "summary"
    assert ir.bullets()[0][1] == long_line
