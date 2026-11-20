"""The three model calls for a full-text reading, and the guided-pick call."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from agent_runtime.structured import complete_json
from agent_runtime.types import ChatMessage

from . import prompts
from .schemas import GuidedNotes, LanguageNotes, SummaryQuiz, TranslationBatch

BATCH = 30  # sentences per translation call, to stay well inside the output limit


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0
    seconds: dict[str, float] = field(default_factory=dict)

    def add(self, result: Any) -> None:
        self.input_tokens += result.input_tokens
        self.output_tokens += result.output_tokens
        self.calls += result.attempts


def article_block(sentences: list[tuple[str, str]]) -> str:
    return "<article>\n" + "\n".join(f"{sid}: {text}" for sid, text in sentences) + "\n</article>"


def _with_feedback(text: str, feedback: list[str] | None) -> str:
    if not feedback:
        return text
    return text + "\n\nA previous answer had these problems; avoid them:\n- " + "\n- ".join(feedback[:20])


def translate(llm: Any, sentences: list[tuple[str, str]], usage: Usage) -> dict[str, str]:
    out: dict[str, str] = {}
    for start in range(0, len(sentences), BATCH):
        batch = sentences[start : start + BATCH]
        wanted = {sid for sid, _ in batch}
        missing_note: list[str] | None = None
        for _ in range(2):
            todo = [(sid, t) for sid, t in batch if sid not in out]
            result = complete_json(
                llm, TranslationBatch, prompts.TRANSLATE,
                [ChatMessage("user", _with_feedback(article_block(todo), missing_note))],
                max_tokens=6000, temperature=0.2,
            )  # fmt: skip
            usage.add(result)
            for item in result.value.translations:
                if item.id in wanted and item.zh.strip():
                    out[item.id] = item.zh.strip()
            missing = [sid for sid in wanted if sid not in out]
            if not missing:
                break
            missing_note = [f"no translation was returned for {', '.join(sorted(missing))}"]
    return out


def language_notes(
    llm: Any, sentences: list[tuple[str, str]], usage: Usage, feedback: list[str] | None = None
) -> LanguageNotes:
    result = complete_json(
        llm, LanguageNotes, prompts.LANGUAGE,
        [ChatMessage("user", _with_feedback(article_block(sentences), feedback))],
        max_tokens=8000, temperature=0.3,
    )  # fmt: skip
    usage.add(result)
    return result.value


def summary_quiz(
    llm: Any, sentences: list[tuple[str, str]], usage: Usage, feedback: list[str] | None = None
) -> SummaryQuiz:
    result = complete_json(
        llm, SummaryQuiz, prompts.SUMMARY,
        [ChatMessage("user", _with_feedback(article_block(sentences), feedback))],
        max_tokens=3000, temperature=0.3,
    )  # fmt: skip
    usage.add(result)
    return result.value


def guided_notes(llm: Any, title: str, lead: str, usage: Usage) -> GuidedNotes:
    result = complete_json(
        llm, GuidedNotes, prompts.GUIDED,
        [ChatMessage("user", f"<article>\nheadline: {title}\nlead: {lead}\n</article>")],
        max_tokens=3000, temperature=0.3,
    )  # fmt: skip
    usage.add(result)
    return result.value
