"""Stage 9: the gates every rewrite passes before the member sees it (docs/AGENT-PLATFORM.md §7.7).

Order: protected fields → truth guard (rules, then entailment) → writing rules → ATS. The first three judge
one line at a time and decide whether it stays; the last compares the whole résumé before and after.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field

from ..harness import RunContext, StageFailed
from ..structured import StructuredOutputError
from . import prompts
from .rules import ats, truth, writing
from .rules.truth import Flag, Sources
from .schemas import ATSReport, Change, EntailmentReply, Fact, JDAnalysis, ResumeIR, TitleChange, WritingReport

MAX_CONFIRMED_BULLETS = 2  # besides the skills list and the summary
MAX_LINE = 400
_PLACEHOLDER = re.compile(r"\[(?:NAME|EMAIL|PHONE|LINK|ADDRESS|CONTACT)\]")
_CREDENTIALS = re.compile(r"certif|licen[cs]|languages?$|证书|语言", re.I)
_ATS_PARTS = ("keyword_match", "skills_coverage", "title_match", "section_completeness", "date_consistency")


# -- 1. protected fields -------------------------------------------------------------------------
def protected(path: str, ir: ResumeIR) -> str | None:
    """Why a path may not be rewritten, or None. Employers, titles, dates, schools and degrees are not lines at
    all, so any path that is not a line is refused; education and credentials are refused as whole sections."""
    m = re.fullmatch(r"(\w+)\[(\d+)\]\.entries\[(\d+)\]\.bullets\[(\d+)\]", path)
    if not m:
        return "not_a_line"
    kind, si = m.group(1), int(m.group(2))
    if si >= len(ir.sections) or ir.sections[si].kind != kind:
        return "unknown_line"
    section = ir.sections[si]
    if path not in dict(ir.bullets()):
        return "unknown_line"
    if kind in ("education", "header") or _CREDENTIALS.search(section.title):
        return "credentials"
    return None


def placeholders_kept(original: str, revised: str) -> bool:
    return Counter(_PLACEHOLDER.findall(original)) == Counter(_PLACEHOLDER.findall(revised))


def clean_line(text: str) -> str:
    """One line of plain text: a rewrite may not smuggle in a new line, a heading or a bullet mark."""
    text = re.sub(r"\s+", " ", re.sub(r"[\u0000-\u001f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", " ", text)).strip()
    return re.sub(r"^(?:[•●▪◦‣∙○■*–—-]\s+|\d+[.)]\s+)", "", text)


# -- 2. truth guard ---------------------------------------------------------------------------------
def rule_flags(change: Change, sources: Sources, *, condensed: bool) -> list[Flag]:
    if len(change.revised) > MAX_LINE:
        return [Flag("writing", "too_long")]
    if not placeholders_kept(change.original, change.revised):
        return [Flag("protected", "contact_or_link")]
    flags = truth.check(change.revised, change.path, sources, change.support)
    if not condensed:
        flags += truth.dropped_facts(change.original, change.revised, strict=bool(change.keywords))
    return list(dict.fromkeys(flags))


def entailment(ctx: RunContext, changes: list[Change], sources: Sources) -> dict[str, str]:
    """change id -> the words that go beyond the sources. The judge sees the line's own job, what the change
    cites and the member's facts, not the whole résumé: a tool used elsewhere does not support this line."""
    if not changes:
        return {}
    items = [{"change_id": c.id, **evidence(c, sources), "rewritten": c.revised} for c in changes]
    try:
        reply = ctx.call_json(
            EntailmentReply,
            prompts.entailment_system(),
            "",
            data=prompts.entailment_input(items),
            profile="judge",
            agent="entailment",
            max_tokens=3000,
            temperature=0,
        )
    except StructuredOutputError as exc:
        # Without a verdict nothing can be shown as true: stop rather than let unchecked lines through
        raise StageFailed("truth_check_failed", "The rewritten lines could not be checked.") from exc
    counts = Counter(i.change_id for i in reply.items)
    verdicts = {i.change_id: i for i in reply.items if counts[i.change_id] == 1}
    out = {}
    for c in changes:
        verdict = verdicts.get(c.id)
        if verdict is None:
            out[c.id] = "not_checked"
        elif not verdict.supported or verdict.unsupported.strip():
            out[c.id] = verdict.unsupported or "unsupported"
    return out


def evidence(change: Change, sources: Sources) -> dict[str, object]:
    """Give the judge only eligible evidence. Neighbouring tasks can prime unsupported associations."""
    entry = re.match(r"\w+\[(\d+)\]\.entries\[(\d+)\]", change.path)
    out: dict[str, object] = {"line": change.original}
    if entry:
        e = sources.ir.sections[int(entry.group(1))].entries[int(entry.group(2))]
        out["job"] = ", ".join(p for p in (e.heading, e.org) if p)
    if change.path.startswith(("summary[", "skills[")):
        out["cited"] = [sources.bullets[p] for p in change.support if p in sources.bullets]
    out["member_said"] = [
        confirmed(f) for f in sources.facts if f.keyword in change.keywords or f.target == change.path
    ]
    return out


def confirmed(fact: Fact) -> str:
    if fact.question and fact.text:
        return f"asked “{fact.question}”, they answered “{fact.text}”"
    return f"{fact.keyword}: {fact.text}" if fact.keyword else fact.text


def with_keywords(change: Change, sources: Sources) -> Change:
    """Record which confirmed skills a change brings in; placement limits and strict checks depend on it."""
    added = [
        f.keyword
        for f in sources.confirmed()
        if truth.mentions(f.keyword, change.revised) and not truth.mentions(f.keyword, change.original)
    ]
    return change.model_copy(update={"keywords": added}) if added != change.keywords else change


def over_placed(changes: list[Change]) -> dict[str, str]:
    """Changes beyond the places a confirmed skill may take: the skills list, the summary, two other lines."""
    used: Counter[tuple[str, str]] = Counter()
    out = {}
    for c in changes:
        area = c.path.split("[", 1)[0]
        area = area if area in ("skills", "summary") else "line"
        limit = MAX_CONFIRMED_BULLETS if area == "line" else 1
        over = [k for k in c.keywords if used[(k.lower(), area)] >= limit]
        if over:
            out[c.id] = ", ".join(over)
            continue
        used.update((k.lower(), area) for k in c.keywords)
    return out


# -- 3. writing rules ---------------------------------------------------------------------------------
def overlay(ir: ResumeIR, texts: Mapping[str, str], hidden: Collection[str] = ()) -> ResumeIR:
    """The résumé with some lines replaced and some left out."""
    out = ir.model_copy(deep=True)
    for si, s in enumerate(out.sections):
        for ei, e in enumerate(s.entries):
            kept = []
            for bi, b in enumerate(e.bullets):
                path = f"{s.kind}[{si}].entries[{ei}].bullets[{bi}]"
                if path in hidden:
                    continue
                kept.append(b.model_copy(update={"text": texts[path]}) if path in texts else b)
            e.bullets = kept
    return out


def writing_faults(change: Change, ir: ResumeIR) -> list[str]:
    """Hard writing faults the rewrite has and the original did not."""

    def hard(text: str) -> set[str]:
        report = writing.check(overlay(ir, {change.path: text}))
        return {f.rule for f in report.findings if f.path == change.path and f.level == "hard"}

    return sorted(hard(change.revised) - hard(change.original))


# -- 4. ATS and the whole document ------------------------------------------------------------------------
@dataclass
class DocumentCheck:
    ats_before: ATSReport
    ats_after: ATSReport
    ats_drops: list[str]
    writing: WritingReport
    title_changes: list[TitleChange] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.ats_drops


def check_document(
    ir: ResumeIR, jd: JDAnalysis, texts: Mapping[str, str], hidden: Collection[str], sources: Sources
) -> DocumentCheck:
    before, after = ats.analyse(ir, jd), ats.analyse(overlay(ir, texts, hidden), jd)
    drops = []
    if after.overall < before.overall:
        for part in _ATS_PARTS:
            a, b = getattr(after, part), getattr(before, part)
            if a is not None and b is not None and a < b:
                drops.append(part)
    report = writing.check(overlay(ir, texts))
    report.findings = [f for f in report.findings if f.path not in hidden]
    originals = sources.bullets
    titles = [
        TitleChange(path=p, original=", ".join(truth.job_titles(ir)[:3]), revised=t)
        for p, text in texts.items()
        if (t := truth.new_title(text, originals.get(p, ""), sources))
    ]
    return DocumentCheck(before, after, drops, report, titles)
