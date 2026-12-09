"""ATS analysis in code (docs/AGENT-PLATFORM.md §7.4): reproducible, no model.

Weights: keyword match 0.40, skills coverage 0.20, title match 0.15, section completeness 0.15,
date consistency 0.10. A part that cannot be computed (e.g. the job has no title) is None and its
weight is shared among the others.
"""

from __future__ import annotations

import re

from ..gap import _present, norm
from ..schemas import ATSReport, JDAnalysis, ResumeIR

WEIGHTS = {
    "keyword_match": 0.40,
    "skills_coverage": 0.20,
    "title_match": 0.15,
    "section_completeness": 0.15,
    "date_consistency": 0.10,
}
DATE_STYLES = {
    "mon yyyy": re.compile(
        r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+(?:19|20)\d{2}\b", re.I
    ),
    "mm/yyyy": re.compile(r"\b(?:0?[1-9]|1[0-2])/(?:19|20)\d{2}\b"),
    "yyyy-mm": re.compile(r"\b(?:19|20)\d{2}-(?:0[1-9]|1[0-2])\b"),
    "yyyy": re.compile(r"(?<![/\-\w])(?:19|20)\d{2}(?![/\-\w])"),
}


def analyse(ir: ResumeIR, jd: JDAnalysis) -> ATSReport:
    text = norm(ir.text())
    keywords = list(dict.fromkeys(k for r in jd.requirements for k in r.keywords))
    present = [k for k in keywords if _present(k, text)[0]]
    keyword_match = len(present) / len(keywords) if keywords else None

    must_keywords = list(dict.fromkeys(k for r in jd.requirements if r.kind == "must" for k in r.keywords))
    skills = next((s for s in ir.sections if s.kind == "skills"), None)
    skills_text = (
        norm(
            " ".join(b.text for e in skills.entries for b in e.bullets)
            + " "
            + " ".join(e.heading for e in skills.entries)
        )
        if skills
        else ""
    )
    skills_coverage = (
        sum(1 for k in must_keywords if _present(k, skills_text)[0]) / len(must_keywords)
        if must_keywords and skills
        else (0.0 if must_keywords else None)
    )

    title_words = {w for w in norm(jd.title).split() if len(w) > 2}
    headings = norm(" ".join(e.heading for s in ir.sections if s.kind == "experience" for e in s.entries))
    title_match = (len({w for w in title_words if w in headings.split()}) / len(title_words)) if title_words else None

    kinds = {s.kind for s in ir.sections}
    section_completeness = sum(1 for k in ("experience", "education", "skills") if k in kinds) / 3

    entry_lines = [
        f"{e.heading} {e.org}" for s in ir.sections if s.kind in ("experience", "education") for e in s.entries
    ]
    styles = set()
    for line in entry_lines:
        for name, pattern in DATE_STYLES.items():
            if pattern.search(line):
                styles.add(name)
                break
    date_consistency = (1.0 if len(styles) <= 1 else max(0.0, 1 - 0.5 * (len(styles) - 1))) if entry_lines else None

    parts = {
        "keyword_match": keyword_match,
        "skills_coverage": skills_coverage,
        "title_match": title_match,
        "section_completeness": section_completeness,
        "date_consistency": date_consistency,
    }
    known = {k: v for k, v in parts.items() if v is not None}
    total_weight = sum(WEIGHTS[k] for k in known)
    overall = sum(v * WEIGHTS[k] for k, v in known.items()) / total_weight if total_weight else 0.0
    return ATSReport(
        **{k: (round(v, 3) if v is not None else None) for k, v in parts.items()},
        overall=round(overall, 3),
        missing_keywords=[k for k in keywords if k not in present][:15],
    )
