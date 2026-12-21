"""Offline fixtures: deterministic stand-ins for the model, derived from the article itself, so the
whole pipeline (including verification) runs in tests and without an API key."""

from __future__ import annotations

import re
from typing import Any

from agent_runtime.llm import OfflineLLM, _last_user

from .schemas import GuidedNotes, LanguageNotes, SummaryQuiz, TranslationBatch

_LINE = re.compile(r"^(p\d+s\d+): (.+)$", re.M)


def _sentences(messages: Any) -> list[tuple[str, str]]:
    return _LINE.findall(_last_user(messages))


def _translations(system: str, messages: Any) -> dict:
    return {"translations": [{"id": sid, "zh": f"（示例译文）{text[:24]}"} for sid, text in _sentences(messages)]}


def _vocab(sid: str, word: str) -> dict:
    return {
        "word": word, "lemma": word.lower(), "pos": "noun", "ipa": "", "cefr": "B2",
        "meaning_zh": "（示例释义）", "meaning_en": "(sample meaning)", "sentence_id": sid,
        "collocations": [], "example": {"en": f"This is an example with {word}.", "zh": "（示例例句）"},
    }  # fmt: skip


def _notes(system: str, messages: Any) -> dict:
    sentences = _sentences(messages)
    longest = sorted(sentences, key=lambda s: len(s[1]), reverse=True)[:5]
    long_sentences = []
    for sid, text in longest:
        words = text.split()
        mid = max(1, len(words) // 2)
        long_sentences.append({
            "sentence_id": sid,
            "chunks": [{"text": " ".join(words[:mid]), "role": "subject and verb", "zh": "（前半句）"},
                       {"text": " ".join(words[mid:]), "role": "complement", "zh": "（后半句）"}],
            "explanation_zh": "（示例讲解）",
            "explanation_en": "(Sample explanation.)",
        })  # fmt: skip
    seen: set[str] = set()
    vocab = []
    for sid, text in sentences:
        for w in re.findall(r"\b[a-z]{7,}\b", text):
            if w not in seen and len(vocab) < 12:
                seen.add(w)
                vocab.append(_vocab(sid, w))
    writing = [
        {"expression": f"Sample expression {i}", "function": "example", "example": "For example, ...", "zh": "（示例）"}
        for i in range(6)
    ]
    speaking = [
        {"expression": f"Sample phrase {i}", "topic": "daily life", "example": "I'd say ...", "zh": "（示例）"}
        for i in range(6)
    ]
    return {
        "long_sentences": long_sentences,
        "vocabulary": vocab,
        "idioms": [],
        "ielts": {"writing": writing, "speaking": speaking},
    }


def _summary(system: str, messages: Any) -> dict:
    return {
        "summary": {"en": "(Sample summary.)", "zh": "（示例摘要）"},
        "discussion": [{"en": f"Sample question {i}?", "zh": f"示例问题 {i}？"} for i in range(1, 4)],
        "quiz": [
            {
                "question": f"Sample question {i}?",
                "options": ["A", "B", "C"],
                "answer_index": 0,
                "explanation_zh": "（示例）",
                "explanation_en": "(Sample.)",
            }
            for i in range(1, 6)
        ],
    }


def _guided(system: str, messages: Any) -> dict:
    text = _last_user(messages)
    words = [w for w in re.findall(r"\b[a-z]{7,}\b", text)][:6] or ["example"]
    lead = re.search(r"headline: (.+)", text)
    phrase = " ".join((lead.group(1) if lead else "sample").split()[:2])
    return {
        "background": {"en": "(Sample background.)", "zh": "（示例背景）"},
        "pre_reading": [_vocab("lead", w) for w in words],
        "watch_for": [{"phrase": phrase, "meaning_zh": "（示例）", "meaning_en": "(sample)", "register": "neutral",
                       "sentence_id": "lead", "note_zh": ""}],
    }  # fmt: skip


OfflineLLM.register_fixture(TranslationBatch, _translations)
OfflineLLM.register_fixture(LanguageNotes, _notes)
OfflineLLM.register_fixture(SummaryQuiz, _summary)
OfflineLLM.register_fixture(GuidedNotes, _guided)
