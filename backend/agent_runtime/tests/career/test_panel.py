from __future__ import annotations

import pytest
from pydantic import ValidationError

from agent_runtime.career.panel import _Refs, aggregate, disagreements, reply_schema
from agent_runtime.career.parse import parse
from agent_runtime.career.redact import redact

DIMS = ("scan_clarity", "conventions", "red_flags")
B0 = "experience[1].entries[0].bullets[0]"


def reply(values, *, interview=None, target=B0, quote="", refs=(B0,)):
    schema = reply_schema("hr", DIMS)
    return schema.model_validate(
        {
            "scores": [
                {"dimension": d, "value": v, "rationale": f"{d}={v}", "refs": list(refs)}
                for d, v in zip(DIMS, values, strict=True)
            ],
            "findings": [
                {
                    "id": "f1",
                    "severity": "high",
                    "target": target,
                    "issue": f"issue {values}",
                    "suggestion": "s",
                    "evidence_quote": quote,
                }
            ],
            "would_interview": interview,
        }
    )


@pytest.fixture
def refs(resume_text):
    return _Refs(parse(redact(resume_text)))


def test_median_spread_and_closest_findings(refs):
    replies = [reply((2, 5, 3), interview="yes"), reply((4, 5, 4), interview="no"), reply((3, 5, 3), interview="maybe")]
    review = aggregate("hr", "v1", replies, refs)
    by_dim = {s.dimension: s for s in review.scores}
    assert by_dim["scan_clarity"].value == 3 and by_dim["scan_clarity"].spread == 2
    assert by_dim["conventions"].value == 5 and by_dim["conventions"].spread == 0
    assert by_dim["red_flags"].value == 3 and by_dim["red_flags"].spread == 1
    assert by_dim["scan_clarity"].rationale == "scan_clarity=3"  # taken from a run that gave the median
    assert review.findings[0].issue == "issue (3, 5, 3)"  # the run closest to the medians
    assert review.findings[0].id == "hr-1"
    assert review.would_interview == "maybe"
    assert review.runs == 3
    assert [(d.role, d.dimension) for d in disagreements([review])] == [("hr", "scan_clarity")]


def test_unknown_references_are_cleaned(refs):
    review = aggregate(
        "hr",
        "v1",
        [reply((3, 3, 3), target="experience[7].entries[0].bullets[0]", quote="never written", refs=("nowhere", B0))],
        refs,
    )
    assert review.findings[0].target == "document"
    assert review.findings[0].evidence_quote == ""
    assert review.scores[0].refs == [B0]


def test_real_quote_is_kept(refs):
    quote = "Built REST APIs in Python and Django"
    review = aggregate("hr", "v1", [reply((3, 3, 3), quote=quote)], refs)
    assert review.findings[0].evidence_quote == quote


def test_reply_schema_requires_each_dimension_exactly_once():
    schema = reply_schema("hr", DIMS)
    ok = {"dimension": "scan_clarity", "value": 3, "rationale": "r"}
    with pytest.raises(ValidationError):
        schema.model_validate({"scores": [ok, {**ok, "dimension": "conventions"}]})
    with pytest.raises(ValidationError):
        schema.model_validate({"scores": [ok, {**ok, "dimension": "conventions"}, {**ok, "dimension": "made_up"}]})
    with pytest.raises(ValidationError):
        schema.model_validate({"scores": [ok, ok, {**ok, "dimension": "conventions"}]})
    names = schema.model_json_schema()["$defs"]["Score_hr"]["properties"]["dimension"]["enum"]
    assert names == list(DIMS)
