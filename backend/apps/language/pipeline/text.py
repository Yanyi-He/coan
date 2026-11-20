"""Deterministic text handling for the weekly reading: paragraphs, sentences, difficulty.

The article is split into numbered sentences *before* any model sees it, so every sentence the
reader shows is an exact piece of the source, and the model only adds translations and notes
that point at sentence ids.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

_BLOCK = re.compile(r"<\s*(p|li|h[2-4]|blockquote)\b[^>]*>(.*?)<\s*/\s*\1\s*>", re.I | re.S)
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
# Lines that belong to the publisher's furniture, not the story
_SKIP = re.compile(
    r"^(read more|related|this (post|story|article) (was|is) (originally|first)|originally published|"
    r"photo:|image:|screenshot|subscribe|support global voices|click here|"
    r"(photo|image|picture|screenshot|featured image)s? (by|from|via|courtesy)\b)",
    re.I,
)
# Image credits ("… Used with permission", "… (CC BY 2.0)") are captions, not story text
_CAPTION = re.compile(
    r"(used with permission\.?|courtesy of [^.]+\.?|\(cc by[^)]*\)|via (flickr|wikimedia)[^.]*\.?)\s*$", re.I
)
_ABBREV = (
    "Mr.",
    "Mrs.",
    "Ms.",
    "Dr.",
    "Prof.",
    "St.",
    "U.S.",
    "U.K.",
    "e.g.",
    "i.e.",
    "etc.",
    "No.",
    "vs.",
    "Jr.",
    "Sr.",
)
_SENT_END = re.compile(r"(?<=[.!?…])[\"'”’)]*\s+(?=[\"'“‘(]?[A-Z0-9])")


def clean(fragment: str) -> str:
    return _WS.sub(" ", html.unescape(_TAG.sub(" ", fragment))).strip()


def html_to_paragraphs(body: str, *, min_words: int = 6) -> list[str]:
    """Paragraph texts from article HTML, without captions, embeds or publisher notes."""
    paragraphs = []
    for _, inner in _BLOCK.findall(body or ""):
        text = clean(inner)
        if len(text.split()) < min_words or _SKIP.match(text) or _CAPTION.search(text):
            continue
        paragraphs.append(text)
    return paragraphs


def split_sentences(paragraph: str) -> list[str]:
    protected = paragraph
    for i, abbr in enumerate(_ABBREV):
        protected = protected.replace(abbr, abbr.replace(".", f"\x00{i}\x00"))
    parts = _SENT_END.split(protected)
    out = []
    for part in parts:
        for i, abbr in enumerate(_ABBREV):
            part = part.replace(abbr.replace(".", f"\x00{i}\x00"), abbr)
        part = part.strip()
        if part:
            out.append(part)
    return out


def segment(paragraphs: list[str]) -> list[dict]:
    """[{"id": "p1", "sentences": [{"id": "p1s1", "en": "..."}]}]"""
    return [
        {"id": f"p{pi}", "sentences": [{"id": f"p{pi}s{si}", "en": s} for si, s in enumerate(split_sentences(p), 1)]}
        for pi, p in enumerate(paragraphs, 1)
    ]


def word_count(paragraphs: list[str]) -> int:
    return sum(len(p.split()) for p in paragraphs)


_VOWELS = re.compile(r"[aeiouy]+", re.I)


def _syllables(word: str) -> int:
    w = word.lower().strip(".,;:!?\"'()")
    if not w:
        return 0
    n = len(_VOWELS.findall(w))
    if w.endswith("e") and not w.endswith(("le", "ee")) and n > 1:
        n -= 1
    return max(1, n)


@dataclass(frozen=True)
class Difficulty:
    grade: float  # Flesch–Kincaid grade level
    cefr: str


def estimate_difficulty(paragraphs: list[str]) -> Difficulty:
    """A rough CEFR band from the Flesch–Kincaid grade. Deterministic; shown as an estimate."""
    sentences = [s for p in paragraphs for s in split_sentences(p)]
    words = [w for s in sentences for w in s.split()]
    if not sentences or not words:
        return Difficulty(0.0, "A2")
    grade = 0.39 * (len(words) / len(sentences)) + 11.8 * (sum(_syllables(w) for w in words) / len(words)) - 15.59
    cefr = "A2" if grade < 6 else "B1" if grade < 8.5 else "B2" if grade < 11 else "C1" if grade < 14 else "C2"
    return Difficulty(round(grade, 1), cefr)


def read_minutes(words: int) -> int:
    return max(1, round(words / 160))  # a comfortable pace for a second-language reader
