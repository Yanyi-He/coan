"""Stage 11: the member's decisions, applied by code (docs/AGENT-PLATFORM.md §7.8). No model, so it runs at
once, can be repeated until the review expires, and gives the same result for the same decisions."""

from __future__ import annotations

from .gates import clean_line, overlay, placeholders_kept
from .render import Header, document, pages
from .rules import ats, truth, writing
from .rules.numbers import unsupported
from .rules.truth import Sources
from .schemas import Decisions, EditWarning, Fact, FinalResume, JDAnalysis, ResumeIR, Selection, Tailored

_HEADER = Header("Name Surname", ("name@example.com | (000) 000-0000 | City", "linkedin.com/in/name"))


def finalize(
    ir: ResumeIR, jd: JDAnalysis, selection: Selection, tailored: Tailored, sources: Sources, decisions: Decisions
) -> FinalResume:
    """Lines the member did not decide on keep their original text."""
    changes = {c.id: c for c in tailored.changes}
    reverted = {t.path for t in decisions.title_changes if not t.keep}
    texts: dict[str, str] = {}
    warnings: list[EditWarning] = []
    facts: list[Fact] = []
    accepted = edited = 0
    for d in {d.change_id: d for d in decisions.changes}.values():
        change = changes.get(d.change_id)
        if change is None or d.action == "reject" or change.path in reverted:
            continue
        if d.action == "accept":
            texts[change.path] = change.revised
            accepted += 1
            continue
        text = clean_line(d.text)
        if not text or text == change.original:
            continue
        if text == change.revised:
            texts[change.path] = text
            accepted += 1
            continue
        texts[change.path] = text
        edited += 1
        if not placeholders_kept(change.original, text):
            warnings.append(EditWarning(change_id=change.id, kind="protected", detail="contact_or_link"))
        for flag in truth.check(text, change.path, sources, change.support):
            detail = _as_written(flag.detail, text)
            warnings.append(EditWarning(change_id=change.id, kind=flag.kind, detail=detail))
            if flag.kind == "new_skill":
                facts.append(Fact(id="", kind="skill", keyword=detail, text=text, target=change.path))
        # One fact per line, holding the member's sentence: a bare number would mean nothing later
        if unsupported(text, sources.figures_for(change.path), change.original, elsewhere=sources.resume):
            facts.append(Fact(id="", kind="metric", text=text, target=change.path))

    hidden = [p for p in selection.with_decision("hide") if p not in set(decisions.restored)]
    final = overlay(ir, texts, set(hidden))
    return FinalResume(
        decisions=decisions,
        texts=texts,
        hidden=hidden,
        accepted=accepted,
        edited=edited,
        rejected=len(changes) - accepted - edited,
        warnings=warnings,
        new_facts=facts,
        ats=ats.analyse(final, jd),
        writing=writing.check(final),
        pages=pages(document(ir, texts=texts, hidden=set(hidden), header=_HEADER)),
    )


def _as_written(term: str, text: str) -> str:
    """The term with the member's own capital letters: the word lists are in lower case."""
    at = text.lower().find(term.lower())
    return text[at : at + len(term)] if at >= 0 else term
