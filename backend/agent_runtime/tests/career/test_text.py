from __future__ import annotations

from agent_runtime.career.text import cjk_space, for_member, strip_finding_ids


def test_cjk_space_separates_chinese_from_latin_and_digits():
    assert (
        cjk_space("候选人具备6年数据工程经验，覆盖Airflow和dbt") == "候选人具备 6 年数据工程经验，覆盖 Airflow 和 dbt"
    )
    assert cjk_space("已经有空格的 Python 不变") == "已经有空格的 Python 不变"
    assert cjk_space("Plain English text") == "Plain English text"


def test_finding_ids_are_removed_from_member_text():
    assert strip_finding_ids("多位评审（hr-1、hm-1、coach-2、peer-1）一致指出") == "多位评审一致指出"
    assert strip_finding_ids("Add the outcome (hm-5).") == "Add the outcome."
    assert strip_finding_ids("Two reviewers (hr-3, peer-12) agree") == "Two reviewers agree"
    assert strip_finding_ids("ISO-9001 (2015) stays") == "ISO-9001 (2015) stays"


def test_for_member_cleans_model_text_and_leaves_verbatim_fields():
    report = {
        "plan": {"summary": "补上Databricks经验（hr-1）", "items": [{"target": "experience[1].entries[0].bullets[0]"}]},
        "job": {"requirements": [{"text": "熟悉GCP", "quote": "熟悉GCP和BigQuery", "keywords": ["GCP"]}]},
        "resume": {"bullets": {"p": "用Python写了ETL"}},
    }
    out = for_member(report, lang="zh")
    assert out["plan"]["summary"] == "补上 Databricks 经验"
    assert out["job"]["requirements"][0]["text"] == "熟悉 GCP"
    assert out["job"]["requirements"][0]["quote"] == "熟悉GCP和BigQuery"
    assert out["resume"]["bullets"]["p"] == "用Python写了ETL"
    assert for_member({"summary": "Fits well (hm-2)."}, lang="en") == {"summary": "Fits well."}
