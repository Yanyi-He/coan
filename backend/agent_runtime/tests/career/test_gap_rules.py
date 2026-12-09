from __future__ import annotations

import pytest

from agent_runtime.career.gap import apply_semantic, fit, keyword_gap
from agent_runtime.career.parse import parse
from agent_runtime.career.redact import redact
from agent_runtime.career.rules import ats, writing
from agent_runtime.career.schemas import JDAnalysis, SemanticMatches


def jd(reqs, title="Backend Developer"):
    return JDAnalysis(
        title=title,
        job_family="it",
        screener_persona={"who": "recruiter"},
        requirements=[
            {
                "id": f"r{i + 1}",
                "kind": kind,
                "text": text,
                "quote": text,
                "keywords": kws,
                "weight": 2,
                "weight_basis": "structure",
            }
            for i, (kind, text, kws) in enumerate(reqs)
        ],
    )


@pytest.fixture
def ir(resume_text):
    return parse(redact(resume_text))


def test_keyword_buckets_and_aliases(ir):
    analysis = keyword_gap(
        ir,
        jd(
            [
                ("must", "Python and Django", ["Python", "Django"]),
                ("must", "Postgres and Kubernetes", ["Postgres", "Kubernetes"]),
                ("must", "Kafka", ["Kafka"]),
                ("nice", "JS", ["JavaScript"]),
            ]
        ),
    )
    buckets = {i.requirement_id: i.bucket for i in analysis.items}
    assert buckets == {"r1": "has", "r2": "partial", "r3": "gap", "r4": "gap"}
    r1 = analysis.items[0]
    assert r1.matched_by == "exact" and r1.support
    assert analysis.items[1].matched_by == "alias"  # Postgres found as PostgreSQL


def test_semantic_upgrades_follow_the_rules(ir):
    job = jd(
        [
            ("must", "Stakeholder management", ["stakeholder management"]),
            ("must", "Kafka streaming", ["Kafka"]),
            ("must", "Python", ["Python"]),
        ]
    )
    analysis = keyword_gap(ir, job)
    matches = SemanticMatches(
        matches=[
            # supported: the bullet mentions reporting to department heads (shares "management"? no) -> words
            {"requirement_id": "r1", "bucket": "partial", "support": ["experience[1].entries[1].bullets[1]"]},
            {
                "requirement_id": "r2",
                "bucket": "has",
                "support": ["experience[1].entries[9].bullets[0]"],
            },  # no such bullet
            {
                "requirement_id": "r3",
                "bucket": "partial",
                "support": ["experience[1].entries[0].bullets[0]"],
            },  # downgrade
            {"requirement_id": "r9", "bucket": "has", "support": ["experience[1].entries[0].bullets[0]"]},  # unknown
        ]
    )
    analysis, rejected = apply_semantic(analysis, matches, ir, job)
    buckets = {i.requirement_id: i.bucket for i in analysis.items}
    assert buckets["r2"] == "gap" and buckets["r3"] == "has"
    reasons = " ".join(rejected)
    assert "cites no existing bullet" in reasons and "not an upgrade" in reasons and "unknown requirement" in reasons
    # r1 cites a bullet that shares no content word with "stakeholder management": rejected too
    assert buckets["r1"] == "gap"


def test_semantic_upgrade_accepted_when_bullet_is_related(ir):
    job = jd([("must", "Budget reporting to department heads", ["budget forecasting"])])
    analysis = keyword_gap(ir, job)
    assert analysis.items[0].bucket == "gap"
    matches = SemanticMatches(
        matches=[{"requirement_id": "r1", "bucket": "partial", "support": ["experience[1].entries[1].bullets[1]"]}]
    )
    analysis, rejected = apply_semantic(analysis, matches, ir, job)
    assert not rejected
    assert analysis.items[0].bucket == "partial" and analysis.items[0].matched_by == "semantic"


@pytest.mark.parametrize(
    "buckets, verdict",
    [
        (["has", "has", "has", "gap"], "fit"),
        (["has", "has", "gap", "gap"], "stretch"),
        (["partial", "gap", "gap", "gap"], "far"),
    ],
)
def test_fit_thresholds(ir, buckets, verdict):
    job = jd([("must", f"req {i}", [f"kw{i}"]) for i in range(4)])
    analysis = keyword_gap(ir, job)
    for item, bucket in zip(analysis.items, buckets, strict=True):
        item.bucket = bucket
    result = fit(analysis, job)
    assert result.verdict == verdict
    assert result.must_total == 4
    assert len(result.missing_must) == buckets.count("gap")


def test_ats_parts_and_weight_redistribution(ir):
    job = jd([("must", "Python", ["Python"]), ("must", "Kafka", ["Kafka"])], title="")
    report = ats.analyse(ir, job)
    assert report.title_match is None  # no title: its weight is shared among the others
    assert report.keyword_match == 0.5
    assert report.skills_coverage == 0.5
    assert report.section_completeness == 1.0
    assert report.missing_keywords == ["Kafka"]
    parts = {
        "keyword_match": 0.5,
        "skills_coverage": 0.5,
        "section_completeness": 1.0,
        "date_consistency": report.date_consistency,
    }
    weights = {"keyword_match": 0.40, "skills_coverage": 0.20, "section_completeness": 0.15, "date_consistency": 0.10}
    expected = sum(parts[k] * w for k, w in weights.items()) / sum(weights.values())
    assert report.overall == pytest.approx(expected, abs=0.001)


def test_writing_rules(ir):
    report = writing.check(ir)
    rules = {(f.path, f.rule) for f in report.findings}
    assert ("experience[1].entries[0].bullets[1]", "weak_opening") in rules  # Responsible for
    assert ("experience[1].entries[0].bullets[2]", "weak_opening") in rules  # Helped with
    assert ("experience[1].entries[0].bullets[2]", "no_result") in rules
    assert not any(p == "experience[1].entries[0].bullets[0]" and r == "no_result" for p, r in rules)
    assert 0 <= report.score < 1


def test_writing_flags_first_person_and_length():
    ir = parse("EXPERIENCE\nClerk, Example 2020 - 2022\n- I managed the front desk\n- " + "word " * 40 + "\n")
    rules = {f.rule for f in writing.check(ir).findings}
    assert {"first_person", "too_long"} <= rules
