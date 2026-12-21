"""Choose, annotate, verify and store one week's reading."""

from __future__ import annotations

import logging
import re
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml
from django.conf import settings
from django.utils import timezone

from ..models import ReadingSource, WeeklyRead
from . import annotate, text
from .feeds import Candidate, parse_rss
from .prompts import PROMPT_VERSION
from .schemas import Bilingual, Meta, Paragraph, Sentence, WeeklyPayload
from .verify import verify_full_text, verify_guided

log = logging.getLogger(__name__)

DATA = Path(__file__).resolve().parent.parent / "data"
_TOPICS = yaml.safe_load((DATA / "topics.yaml").read_text())
BLOCKED = tuple(_TOPICS["blocked"])
RELEVANT = tuple(_TOPICS["relevant"])
# Each relevant word found adds this much, up to the cap: enough to win between two readable articles,
# not enough to pick one that is too long or too hard.
RELEVANCE_STEP, RELEVANCE_CAP = 0.1, 0.4
WORDS_IDEAL = (500, 900)
WORDS_ALLOWED = (350, 1300)
GOOD_LEVELS = {"B1", "B2", "C1"}
RECENT_WEEKS = 26
REPAIR_ROUNDS = 2


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def is_blocked(candidate: Candidate) -> bool:
    haystack = " ".join([candidate.title, *candidate.categories]).lower()
    return any(f" {word} " in f" {haystack} " for word in BLOCKED)


def relevance(candidate: Candidate, paragraphs: list[str]) -> float:
    """How much the article has to do with settling in Canada (words listed in topics.yaml)."""
    haystack = (
        " " + re.sub(r"[^a-z]+", " ", " ".join([candidate.title, *candidate.categories, *paragraphs]).lower()) + " "
    )
    hits = sum(f" {word} " in haystack for word in RELEVANT)
    return min(RELEVANCE_CAP, hits * RELEVANCE_STEP)


def score(candidate: Candidate, recent_urls: set[str]) -> float | None:
    """Higher is better; None means the candidate can't be used."""
    if candidate.url in recent_urls or is_blocked(candidate):
        return None
    paragraphs = text.html_to_paragraphs(candidate.body_html)
    words = text.word_count(paragraphs)
    if not WORDS_ALLOWED[0] <= words <= WORDS_ALLOWED[1]:
        return None
    level = text.estimate_difficulty(paragraphs).cefr
    value = 1.0
    if not WORDS_IDEAL[0] <= words <= WORDS_IDEAL[1]:
        value -= 0.3
    if level not in GOOD_LEVELS:
        value -= 0.4
    if candidate.published_at:
        age_days = (timezone.now() - candidate.published_at).days
        value -= min(0.3, max(0, age_days) / 60)
    return value + relevance(candidate, paragraphs)


def fetch_candidates(sources: list[ReadingSource], client: Any) -> list[tuple[ReadingSource, Candidate]]:
    found = []
    for source in sources:
        try:
            client.ensure_allowed(source.feed_url)
            res = client.request("GET", source.feed_url)
            found += [(source, c) for c in parse_rss(res.content)]
        except Exception as exc:  # one broken feed shouldn't stop the week
            log.warning("language.feed_failed", extra={"source": source.key, "error": repr(exc)})
    return found


def _meta(source: ReadingSource, candidate: Candidate, paragraphs: list[str]) -> Meta:
    words = text.word_count(paragraphs)
    return Meta(
        title=candidate.title, source=source.name, author=candidate.author, url=candidate.url,
        published_at=candidate.published_at.isoformat() if candidate.published_at else None,
        license=source.license, license_url=source.license_url,
        attribution=source.attribution.format(author=candidate.author or source.name, url=candidate.url),
        word_count=words, cefr=text.estimate_difficulty(paragraphs).cefr, read_minutes=text.read_minutes(words),
        topics=candidate.categories[:5],
    )  # fmt: skip


def build_full_text(
    source: ReadingSource, candidate: Candidate, llm: Any
) -> tuple[WeeklyPayload, str, list[str], annotate.Usage]:
    paragraphs = text.html_to_paragraphs(candidate.body_html)
    source_text = "\n\n".join(paragraphs)
    seg = text.segment(paragraphs)
    flat = [(s["id"], s["en"]) for p in seg for s in p["sentences"]]
    usage = annotate.Usage()

    started = time.monotonic()
    zh = annotate.translate(llm, flat, usage)
    usage.seconds["translate"] = round(time.monotonic() - started, 1)
    started = time.monotonic()
    notes = annotate.language_notes(llm, flat, usage)
    usage.seconds["language"] = round(time.monotonic() - started, 1)
    started = time.monotonic()
    sq = annotate.summary_quiz(llm, flat, usage)
    usage.seconds["summary"] = round(time.monotonic() - started, 1)

    def assemble() -> WeeklyPayload:
        return WeeklyPayload(
            meta=_meta(source, candidate, paragraphs),
            summary=sq.summary,
            paragraphs=[
                Paragraph(
                    id=p["id"],
                    sentences=[Sentence(id=s["id"], en=s["en"], zh=zh.get(s["id"], "")) for s in p["sentences"]],
                )
                for p in seg
            ],
            long_sentences=notes.long_sentences, vocabulary=notes.vocabulary, idioms=notes.idioms, ielts=notes.ielts,
            discussion=sq.discussion, quiz=sq.quiz,
        )  # fmt: skip

    payload = assemble()
    problems = verify_full_text(payload, source_text)
    for _ in range(REPAIR_ROUNDS):
        if not problems:
            break
        note_problems = [
            p
            for p in problems
            if p.split(":")[0] in {"long_sentences", "vocabulary", "idioms", "ielts.writing", "ielts.speaking", "ielts"}
        ]
        summary_problems = [p for p in problems if p.startswith(("quiz", "discussion"))]
        if any("missing translation" in p for p in problems):
            zh.update(annotate.translate(llm, [(sid, t) for sid, t in flat if not zh.get(sid)], usage))
        if note_problems:
            notes = annotate.language_notes(llm, flat, usage, feedback=note_problems)
        if summary_problems:
            sq = annotate.summary_quiz(llm, flat, usage, feedback=summary_problems)
        payload = assemble()
        problems = verify_full_text(payload, source_text)
    return payload, source_text, problems, usage


def build_guided(
    source: ReadingSource, candidate: Candidate, llm: Any
) -> tuple[WeeklyPayload, str, list[str], annotate.Usage]:
    lead = text.clean(candidate.summary_html)[:600]
    usage = annotate.Usage()
    notes = annotate.guided_notes(llm, candidate.title, lead, usage)
    payload = WeeklyPayload(
        meta=_meta(source, candidate, [lead]),
        summary=Bilingual(en="", zh=""),
        vocabulary=notes.pre_reading,
        idioms=notes.watch_for,
        background=notes.background,
    )
    return payload, lead, verify_guided(payload, f"{candidate.title} {lead}"), usage


def run_weekly(week: date, mode: str, *, llm: Any, client: Any, force: bool = False) -> WeeklyRead | None:
    """Produce the reading for `week` in `mode`. Idempotent unless `force`. None when nothing fits."""
    week = monday(week)
    existing = WeeklyRead.objects.filter(week=week, mode=mode).first()
    if existing and not force:
        return existing
    sources = list(ReadingSource.objects.filter(is_active=True, mode=mode))
    if not sources:
        return None
    recent = set(
        WeeklyRead.objects.filter(week__gte=week - timedelta(weeks=RECENT_WEEKS))
        .exclude(week=week)
        .values_list("url", flat=True)
    )
    scored = [(score(c, recent) if mode == "full_text" else 1.0, s, c) for s, c in fetch_candidates(sources, client)]
    scored = [row for row in scored if row[0] is not None]
    if not scored:
        log.info("language.no_candidate", extra={"week": str(week), "mode": mode})
        return None
    _, source, candidate = max(scored, key=lambda row: row[0])

    builder = build_full_text if mode == "full_text" else build_guided
    payload, source_text, problems, usage = builder(source, candidate, llm)
    if not getattr(llm, "available", True) and not settings.PUBLISH_OFFLINE_CONTENT:
        problems = ["model: the offline model writes placeholders; generate it again with a real model", *problems]
    status = WeeklyRead.Status.DRAFT if problems else WeeklyRead.Status.PUBLISHED
    obj, _ = WeeklyRead.objects.update_or_create(
        week=week, mode=mode,
        defaults={
            "source": source, "title": candidate.title[:300], "author": candidate.author[:200], "url": candidate.url,
            "published_at": candidate.published_at, "license": source.license, "status": status,
            "source_text": source_text, "payload": payload.model_dump(mode="json"),
            "checks": {"problems": problems, "calls": usage.calls, "seconds": usage.seconds},
            "model": getattr(llm, "name", ""), "prompt_version": PROMPT_VERSION,
            "input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens,
            "published_on": timezone.now() if status == WeeklyRead.Status.PUBLISHED else None,
        },
    )  # fmt: skip
    return obj
