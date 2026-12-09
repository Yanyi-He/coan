"""Résumé text -> ResumeIR, by rules (no model): headings start sections, bullets stay verbatim.

Parsing by rules means every bullet in the IR is a line of the extracted text, so later stages can
only point at text the member actually wrote. Entries inside experience-like sections start at a
non-bullet line; dates are recognised for the entry header.
"""

from __future__ import annotations

import re

from .schemas import Bullet, Entry, ResumeIR, Section

HEADINGS: dict[str, tuple[str, ...]] = {
    "summary": (
        "summary",
        "profile",
        "professional summary",
        "about me",
        "objective",
        "career objective",
        "个人简介",
        "个人总结",
        "自我评价",
        "求职意向",
    ),
    "experience": (
        "experience",
        "work experience",
        "professional experience",
        "employment history",
        "work history",
        "relevant experience",
        "volunteer experience",
        "工作经历",
        "工作经验",
        "实习经历",
    ),
    "education": ("education", "education and training", "academic background", "教育背景", "教育经历"),
    "projects": ("projects", "selected projects", "project experience", "项目经历", "项目经验"),
    "skills": (
        "skills",
        "technical skills",
        "core skills",
        "skills and tools",
        "competencies",
        "languages",
        "certifications",
        "技能",
        "专业技能",
        "证书",
    ),
}
_HEADING_INDEX = {alias: kind for kind, aliases in HEADINGS.items() for alias in aliases}

BULLET = re.compile(r"^\s*(?:[•●▪◦‣∙·\-–—*]|\d+[.)])\s+")
DATE = re.compile(
    r"(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+)?(?:19|20)\d{2}"
    r"(?:\s*[-–—to至]+\s*(?:(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+)?(?:19|20)\d{2}|present|current|now|至今))?",
    re.I,
)


def _norm(line: str) -> str:
    return re.sub(r"[^\w一-鿿 ]+", "", line).strip().lower()


HEADER_LINE_MAX = 120


def is_heading(line: str) -> bool:
    return _heading_kind(line) is not None


def _heading_kind(line: str) -> str | None:
    text = line.strip()
    if not text or len(text) > 40 or BULLET.match(text):
        return None
    return _HEADING_INDEX.get(_norm(text))


def parse(text: str) -> ResumeIR:
    sections: list[Section] = []
    current: Section | None = None
    entry: Entry | None = None

    def new_section(kind: str, title: str) -> Section:
        s = Section(id=f"s{len(sections)}", kind=kind, title=title)  # type: ignore[arg-type]
        sections.append(s)
        return s

    def new_entry(heading: str) -> Entry:
        assert current is not None
        e = Entry(id=f"{current.id}e{len(current.entries)}", heading=heading)
        dates = DATE.findall(heading)
        if dates:
            parts = re.split(r"\s*[-–—]\s*|\s+to\s+|至", dates[0], maxsplit=1)
            e.start = parts[0].strip()
            e.end = parts[1].strip() if len(parts) > 1 else ""
        current.entries.append(e)
        return e

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        kind = _heading_kind(line)
        if kind:
            current, entry = new_section(kind, line), None
            continue
        if current is None or current.kind == "header":
            # Before the first heading: short lines are the header (name, contact, city), which is
            # kept as one entry heading and never as bullets; a long line starts an untitled summary.
            if len(line) <= HEADER_LINE_MAX and (current is None or len(current.entries[0].heading) < 400):
                if current is None:
                    current = new_section("header", "")
                    current.entries.append(Entry(id=f"{current.id}e0"))
                head = current.entries[0]
                head.heading = f"{head.heading} · {line}" if head.heading else line
                continue
            current, entry = new_section("summary", ""), None
        bullet_text = BULLET.sub("", line) if BULLET.match(line) else None
        if current.kind in ("experience", "projects", "education") and bullet_text is None:
            # A non-bullet line opens an entry; a short line right after an entry header without bullets
            # (company, location, dates) extends that header instead.
            if entry is not None and not entry.bullets and len(line) <= 90:
                entry.org = (entry.org + " · " if entry.org else "") + line
                if not entry.start:
                    dates = DATE.findall(line)
                    if dates:
                        parts = re.split(r"\s*[-–—]\s*|\s+to\s+|至", dates[0], maxsplit=1)
                        entry.start = parts[0].strip()
                        entry.end = parts[1].strip() if len(parts) > 1 else ""
                continue
            entry = new_entry(line)
            continue
        if entry is None:
            entry = new_entry("")
        entry.bullets.append(Bullet(id=f"{entry.id}b{len(entry.bullets)}", text=bullet_text or line))
    return ResumeIR(sections=sections)


def bullet_at(ir: ResumeIR, path: str) -> str | None:
    for p, text in ir.bullets():
        if p == path:
            return text
    return None
