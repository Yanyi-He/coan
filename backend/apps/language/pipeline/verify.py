"""Hard checks on a weekly-reading payload. Any problem keeps the reading in draft."""

from __future__ import annotations

import re
from collections import Counter

from .schemas import LanguageNotes, SummaryQuiz, WeeklyPayload

RANGES = {
    "long_sentences": (5, 8),
    "vocabulary": (12, 20),
    "ielts.writing": (6, 10),
    "ielts.speaking": (6, 10),
    "discussion": (3, 3),
    "quiz": (5, 5),
}
_WS = re.compile(r"\s+")
_HAN = re.compile(r"[㐀-鿿]")


def _norm(text: str) -> str:
    return _WS.sub(" ", text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')).strip().lower()


def _stem_forms(word: str) -> set[str]:
    w = word.lower()
    forms = {w}
    for suffix in ("s", "es", "ed", "d", "ing", "ly", "er", "est"):
        forms.add(w + suffix)
        if w.endswith(suffix):
            forms.add(w[: -len(suffix)])
    if w.endswith("y"):
        forms |= {w[:-1] + "ies", w[:-1] + "ied"}
    if w.endswith("e"):
        forms.add(w[:-1] + "ing")
    return forms


def _contains_word(sentence: str, word: str, lemma: str = "") -> bool:
    tokens = set(re.findall(r"[a-z][a-z'\-]*", _norm(sentence)))
    candidates = _stem_forms(word) | (_stem_forms(lemma) if lemma else set())
    if " " in word.strip():
        return _norm(word) in _norm(sentence)
    return bool(tokens & candidates)


def check_notes(notes: LanguageNotes, sentences: dict[str, str]) -> list[str]:
    problems = []
    for ls in notes.long_sentences:
        if ls.sentence_id not in sentences:
            problems.append(f"long_sentences: unknown sentence_id {ls.sentence_id}")
            continue
        joined = " ".join(c.text.strip() for c in ls.chunks)
        if _norm(joined) != _norm(sentences[ls.sentence_id]):
            problems.append(f"long_sentences: chunks of {ls.sentence_id} don't reproduce the sentence")
        problems += _english_problems(f"long_sentences: explanation_en of {ls.sentence_id}", ls.explanation_en)
    for v in notes.vocabulary:
        if v.sentence_id not in sentences:
            problems.append(f"vocabulary: unknown sentence_id {v.sentence_id} for '{v.word}'")
        elif not _contains_word(sentences[v.sentence_id], v.word, v.lemma):
            problems.append(f"vocabulary: '{v.word}' is not in {v.sentence_id}")
    for i in notes.idioms:
        if i.sentence_id not in sentences:
            problems.append(f"idioms: unknown sentence_id {i.sentence_id}")
        elif _norm(i.phrase) not in _norm(sentences[i.sentence_id]):
            problems.append(f"idioms: '{i.phrase}' is not in {i.sentence_id}")
    dupes = [w for w, n in Counter(v.lemma.lower() for v in notes.vocabulary).items() if n > 1]
    if dupes:
        problems.append(f"vocabulary: repeated entries {dupes}")
    counts = {
        "long_sentences": len(notes.long_sentences),
        "vocabulary": len(notes.vocabulary),
        "ielts.writing": len(notes.ielts.writing),
        "ielts.speaking": len(notes.ielts.speaking),
    }
    problems += _range_problems(counts)
    return problems


def check_summary(sq: SummaryQuiz) -> list[str]:
    problems = _range_problems({"discussion": len(sq.discussion), "quiz": len(sq.quiz)})
    for n, q in enumerate(sq.quiz, 1):
        if q.answer_index >= len(q.options):
            problems.append(f"quiz {n}: answer_index is outside the options")
        problems += _english_problems(f"quiz {n}: explanation_en", q.explanation_en)
    return problems


def _english_problems(where: str, text: str) -> list[str]:
    """The English site shows no Chinese, so its explanations must exist and be in English."""
    if not text.strip():
        return [f"{where} is missing"]
    return [f"{where} contains Chinese"] if _HAN.search(text) else []


def _range_problems(counts: dict[str, int]) -> list[str]:
    out = []
    for key, n in counts.items():
        lo, hi = RANGES[key]
        if not lo <= n <= hi:
            out.append(f"{key}: {n} items, expected {lo}–{hi}")
    return out


def verify_full_text(payload: WeeklyPayload, source_text: str) -> list[str]:
    """Every sentence comes from the source in order, covers it, and has a translation; notes point
    at real sentences and quote them exactly; counts are in range."""
    problems = []
    sentences = {s.id: s.en for p in payload.paragraphs for s in p.sentences}
    norm_source = _norm(source_text)
    cursor = 0
    covered = 0
    for p in payload.paragraphs:
        for s in p.sentences:
            if not s.zh.strip():
                problems.append(f"{s.id}: missing translation")
            pos = norm_source.find(_norm(s.en), cursor)
            if pos < 0:
                problems.append(f"{s.id}: not found in the source text (or out of order)")
            else:
                cursor = pos + len(_norm(s.en))
                covered += len(_norm(s.en))
    if norm_source and covered / len(norm_source) < 0.95:
        problems.append(f"sentences cover only {covered / len(norm_source):.0%} of the source")
    if payload.ielts is None:
        problems.append("ielts: missing")
    else:
        notes = LanguageNotes(
            long_sentences=payload.long_sentences, vocabulary=payload.vocabulary, idioms=payload.idioms,
            ielts=payload.ielts,
        )  # fmt: skip
        problems += check_notes(notes, sentences)
    problems += check_summary(SummaryQuiz(summary=payload.summary, discussion=payload.discussion, quiz=payload.quiz))
    return problems


def verify_guided(payload: WeeklyPayload, lead: str) -> list[str]:
    """Guided picks carry no article text, and quote nothing longer than the feed's own standfirst."""
    problems = []
    if payload.paragraphs:
        problems.append("guided reading must not contain article paragraphs")
    if payload.background is None:
        problems.append("background: missing")
    for item in payload.idioms:
        if _norm(item.phrase) not in _norm(lead):
            problems.append(f"watch_for: '{item.phrase}' is not in the headline or standfirst")
    return problems
