"""Stage 7: which lines stay. A model scores relevance and nothing else; code decides, against a page limit
measured with the real fonts (docs/AGENT-PLATFORM.md §7.5).

Nothing is hidden while the résumé fits. When it does not, long lines that matter least for this job are
marked to be shortened first, then the least relevant lines are hidden until it fits. Every job keeps at least
one line, the order never changes, and the member can bring any hidden line back.
"""

from __future__ import annotations

from ..harness import RunContext, SharedContext
from ..structured import StructuredOutputError
from . import prompts
from .gap import _present, norm
from .render import Document, Header, document, pages
from .schemas import BulletChoice, Decision, JDAnalysis, RelevanceReply, ResumeIR, Selection

MAX_PAGES = 2
SHORT = 100  # characters a shortened line is expected to take
LOW = 0.6  # lines at or above this relevance are never shortened to save space
_HEADER = Header("Name Surname", ("name@example.com | (000) 000-0000 | City", "linkedin.com/in/name"))


def candidates(ir: ResumeIR) -> list[tuple[str, str]]:
    return [(p, t) for p, t in ir.bullets() if p.startswith(("experience", "projects"))]


def keyword_relevance(text: str, jd: JDAnalysis) -> float:
    """Weighted share of the requirements a line touches; two solid hits already make it relevant."""
    normed = norm(text)
    score = sum(r.weight for r in jd.requirements if any(_present(k, normed)[0] for k in r.keywords))
    return round(min(1.0, score / 4), 3)


def _measure(ir: ResumeIR, texts: dict[str, str], hidden: set[str]) -> int:
    doc: Document = document(ir, texts=texts, hidden=hidden, header=_HEADER)
    return pages(doc)


def decide(ir: ResumeIR, scores: dict[str, float], sources: dict[str, str], max_pages: int = MAX_PAGES) -> Selection:
    lines = candidates(ir)
    before = _measure(ir, {}, set())
    decisions: dict[str, Decision] = {p: "keep" for p, _ in lines}
    after = before
    if before > max_pages:
        by_relevance = sorted(lines, key=lambda line: (scores[line[0]], -len(line[1])))
        steps: list[tuple[str, Decision]] = [
            (p, "condense") for p, t in by_relevance if len(t) > SHORT * 1.3 and scores[p] < LOW
        ]
        left: dict[str, int] = {}
        for p, _ in lines:
            left[_entry(p)] = left.get(_entry(p), 0) + 1
        for p, _ in by_relevance:
            if left[_entry(p)] > 1:
                left[_entry(p)] -= 1
                steps.append((p, "hide"))
        text = dict(lines)

        def apply(n: int) -> tuple[dict[str, str], set[str]]:
            taken = dict(steps[:n])
            short = {p: text[p][:SHORT] for p, d in steps[:n] if d == "condense"}
            return short, {p for p, d in taken.items() if d == "hide"}

        # Each step only removes text, so the number of pages never grows with n: search for the first that fits
        low, high = 0, len(steps)
        while low < high:
            mid = (low + high) // 2
            if _measure(ir, *apply(mid)) <= max_pages:
                high = mid
            else:
                low = mid + 1
        decisions.update(steps[:low])
        after = _measure(ir, *apply(low))
    return Selection(
        bullets=[
            BulletChoice(path=p, relevance=scores[p], decision=decisions[p], source=sources[p])  # type: ignore[arg-type]
            for p, _ in lines
        ],
        pages_before=before,
        pages_after=after,
    )


def _entry(path: str) -> str:
    return path.rsplit(".bullets", 1)[0]


def select(ctx: RunContext, shared: SharedContext, ir: ResumeIR, jd: JDAnalysis) -> Selection:
    lines = candidates(ir)
    scores = {p: keyword_relevance(t, jd) for p, t in lines}
    sources = dict.fromkeys(scores, "keyword_fallback")
    try:
        reply = ctx.call_json(
            RelevanceReply,
            shared.system,
            prompts.select_task(),
            data=prompts.lines_block([{"id": p} for p, _ in lines]),
            context=shared,
            profile="fast",
            agent="select",
            max_tokens=2500,
            temperature=0,
        )
    except StructuredOutputError:
        ctx.emit("guardrail", {"rule": "relevance", "action": "keyword_fallback"})
    else:
        for item in reply.scores:
            if item.path in scores:
                scores[item.path], sources[item.path] = item.relevance, "llm"
    return decide(ir, scores, sources, int(ctx.inputs.get("max_pages", MAX_PAGES)))
