"""Writing rules, line by line (docs/AGENT-PLATFORM.md §7.4). Pure functions; same input, same result.

hard: weak openings, first-person pronouns, overlong bullets.
soft: no measurable result, stock phrases, tense mixed within an entry, repeated opening verbs.
"""

from __future__ import annotations

import re
from collections import Counter

from ..schemas import ResumeIR, WritingFinding, WritingReport

WEAK_OPENINGS = re.compile(
    r"^(?:responsible for|helped (?:with|to)?|assisted (?:with|in)?|worked on|involved in|duties included|tasked with|"
    r"participated in|in charge of)\b",
    re.I,
)
PRONOUNS = re.compile(r"\b(?:i|me|my|we|our)\b", re.I)
RESULT = re.compile(r"\d|%|\$|percent|million|thousand|\bk\b|increase|decrease|reduc|improv|grew|saved|cut\b", re.I)
STOCK = re.compile(
    r"\b(?:team player|hard[- ]working|detail[- ]oriented|results[- ]driven|go[- ]getter|self[- ]starter|"
    r"think outside the box|synergy|dynamic|passionate|leverag(?:e|ed|ing)|spearhead(?:ed)?|utiliz(?:e|ed))\b",
    re.I,
)
MAX_WORDS = 35
HARD_WEIGHT, SOFT_WEIGHT = 1.0, 0.35


def check(ir: ResumeIR) -> WritingReport:
    findings: list[WritingFinding] = []
    experience = [(p, t) for p, t in ir.bullets() if p.startswith(("experience", "projects"))]

    def add(path: str, rule: str, level: str, excerpt: str) -> None:
        findings.append(WritingFinding(path=path, rule=rule, level=level, excerpt=excerpt[:120]))  # type: ignore[arg-type]

    for path, text in experience:
        if WEAK_OPENINGS.search(text):
            add(path, "weak_opening", "hard", text)
        if PRONOUNS.search(text):
            add(path, "first_person", "hard", text)
        if len(text.split()) > MAX_WORDS:
            add(path, "too_long", "hard", text)
        if not RESULT.search(text):
            add(path, "no_result", "soft", text)
        if STOCK.search(text):
            add(path, "stock_phrase", "soft", STOCK.search(text).group(0))  # type: ignore[union-attr]

    # tense mixed inside one entry: some bullets start with -ed verbs, others with -ing/present
    entries: dict[str, list[tuple[str, str]]] = {}
    for path, text in experience:
        entries.setdefault(path.rsplit(".bullets", 1)[0], []).append((path, text))
    for bullets in entries.values():
        first_words = [t.split()[0].lower() if t.split() else "" for _, t in bullets]
        past = [w for w in first_words if w.endswith("ed")]
        present = [w for w in first_words if w.endswith(("s", "ing")) and not w.endswith(("ss", "us"))]
        if past and present and len(bullets) >= 3:
            add(bullets[0][0], "mixed_tense", "soft", " / ".join(sorted(set(past[:2] + present[:2]))))

    openings = Counter(t.split()[0].lower() for _, t in experience if t.split())
    for word, n in openings.items():
        if n >= 3 and len(word) > 2:
            path = next(p for p, t in experience if t.split() and t.split()[0].lower() == word)
            add(path, "repeated_opening", "soft", f"{word} ×{n}")

    if not experience:
        return WritingReport(findings=findings, score=0.0)
    penalty = sum(HARD_WEIGHT if f.level == "hard" else SOFT_WEIGHT for f in findings)
    score = max(0.0, 1.0 - penalty / (len(experience) * 1.5))
    return WritingReport(findings=findings, score=round(score, 3))
