"""Details that do not belong on a Canadian résumé are taken out before a model sees the text."""

import pytest

from agent_runtime.career.parse import parse
from agent_runtime.career.personal import strip
from agent_runtime.career.redact import bind_vault, redact_with_vault
from agent_runtime.career.render import document


@pytest.mark.parametrize(
    ("line", "left", "kinds"),
    [
        ("Age: 34 | Married | Two children", "", ["age", "marital", "children"]),
        ("Toronto, ON | Age: 34 | a@example.com", "Toronto, ON | a@example.com", ["age"]),
        ("Ana Sample, 29 years old, single", "Ana Sample", ["age", "marital"]),
        ("Female, Married with 2 children", "", ["gender", "children"]),
        ("Date of birth: 1 May 1990", "", ["age"]),
        ("Nationality: Sampleland; Religion: none", "", ["origin", "beliefs"]),
        ("SIN: 000 000 000", "", ["id_number"]),
        ("男 | 34岁 | 已婚已育 | 汉族 | 中共党员", "", ["gender", "age", "children", "origin", "beliefs"]),
        ("性别：女  出生年月：1990年5月  电话：555-0100", "电话：555-0100", ["gender", "age"]),
        ("身高：175cm 、体重：70kg", "", ["body"]),
    ],
)
def test_above_the_first_section(line, left, kinds):
    assert strip(line, bare=True) == (left, kinds)


@pytest.mark.parametrize(
    "line",
    [
        "Lin Sample",
        "Toronto, ON M5V 2T6 | (416) 555-0101",
        "Canadian citizen, legally entitled to work in Canada",
        "Permanent resident | Open work permit",
        "Languages: English, French",
        "多伦多 | 永久居民 | 可立即入职",
    ],
)
def test_contact_lines_and_the_right_to_work_stay(line):
    assert strip(line, bare=True) == (line, [])


@pytest.mark.parametrize(
    "line",
    [
        "- Taught children aged 4 to 6",
        "- Married strategy with data to grow sales by 12%",
        "- Single point of contact for 30 suppliers",
        "- Age-friendly city programme: 12 events",
        "- Male and female fittings, valves, gaskets",
        "Weight-bearing exercise plans for 12 patients",
        "民族舞教师, 示例学校    2016 - 2020",
        "Skills: Excel, single sign-on, SAP",
    ],
)
def test_ordinary_lines_further_down_stay(line):
    assert strip(line, bare=False) == (line, [])


def test_labelled_details_go_from_the_body_too():
    assert strip("- Marital status: Single", bare=False) == ("", ["marital"])
    assert strip("- Languages: English | Date of birth: 1990-05-01", bare=False) == ("- Languages: English", ["age"])


def test_no_value_reaches_the_model_or_the_export_and_other_lines_keep_their_place():
    text = "\n".join(
        [
            "Lin Sample",
            "lin.sample@example.com | (905) 555-0158",
            "Age: 34 | Married | Two children",
            "PERSONAL INFORMATION",
            "- Religion: Samplism",
            "EXPERIENCE",
            "Accountant, Sample Trading    2016 - 2020",
            "- Reported to lin.boss@example.com every month",
            "- Closed the books in 5 working days",
        ]
    )
    redacted = redact_with_vault(text)
    assert redacted.personal == ["age", "marital", "children", "beliefs"]
    ir = parse(redacted.text)
    vault = bind_vault(ir, redacted)
    kept = redacted.text + str(vault.model_dump()) + " ".join(t for _, t in document(ir, vault).fields())
    assert not any(word in kept for word in ("34", "Married", "children", "Samplism"))
    assert vault.header == ["Lin Sample", "lin.sample@example.com | (905) 555-0158"]
    lines = dict(document(ir, vault).fields())
    assert "Reported to lin.boss@example.com every month" in lines.values()  # details further down stay in step


@pytest.mark.parametrize(
    ("line", "left", "kinds"),
    [
        (
            "姓名：示例 性别：女 年龄：34 婚姻：已婚 电话：555-0100",
            "姓名：示例 电话：555-0100",
            ["gender", "age", "marital"],
        ),
        ("DOB: May 1, 1990, (416) 555-0100", "(416) 555-0100", ["age"]),
        ("Age: 34, Married, Toronto, ON", "Toronto, ON", ["age", "marital"]),
        ("Marital status: single, Toronto, ON", "Toronto, ON", ["marital"]),
        ("Nationality: Sampleland, Authorized to work in Canada", "Authorized to work in Canada", ["origin"]),
        ("Born and raised in Toronto", "Born and raised in Toronto", []),
    ],
)
def test_mixed_header_fields(line, left, kinds):
    assert strip(line, bare=True) == (left, kinds)


def test_extra_header_lines_never_bypass_redaction():
    result = redact_with_vault(
        "\n" * 8 + "Age: 34\nLin Sample\nToronto, ON\nEXPERIENCE\n- Trained staff", max_header_lines=1
    )
    assert result.header == ["Lin Sample", "Toronto, ON"]
    assert result.text == "[NAME]\nEXPERIENCE\n- Trained staff"
