"""Groundedness critic: how much of the answer is supported by the cited passages.

Sentence-level lexical support is a cheap, deterministic proxy for NLI-based
faithfulness checks. It is good enough to trigger a revision and to feed the
reward; an LLM judge can be plugged in via ``judge``.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .text import sentences, tokenize
from .types import Passage

CITE = re.compile(r"\[(\d+)\]")
SUPPORT_THRESHOLD = 0.5


@dataclass(frozen=True)
class CriticReport:
    groundedness: float
    citation_coverage: float
    unsupported: list[str]
    score: float

    def as_dict(self) -> dict[str, float]:
        return {
            "groundedness": round(self.groundedness, 3),
            "citation_coverage": round(self.citation_coverage, 3),
            "score": round(self.score, 3),
            "unsupported_count": float(len(self.unsupported)),
        }


TRAILING_CITES = re.compile(r"([.!?。！？])\s*((?:\[\d+\]\s*)+)")


def _claims(answer: str) -> list[str]:
    """Factual-looking sentences: skip short connective text and the disclaimer line."""
    # "Sentence. [1]" → "Sentence [1]." so a trailing marker stays with the sentence it supports.
    answer = TRAILING_CITES.sub(lambda m: f" {m.group(2).strip()}{m.group(1)} ", answer)
    out = []
    for s in sentences(answer):
        plain = CITE.sub("", s).strip()
        if len(tokenize(plain)) >= 4 and not plain.endswith((":", "：")):
            out.append(s)
    return out


def evaluate(
    answer: str,
    passages: Sequence[Passage],
    *,
    ignore: Sequence[str] = (),
    judge: Callable[[str, Sequence[Passage]], float] | None = None,
) -> CriticReport:
    claims = [c for c in _claims(answer) if not any(i and i in c for i in ignore)]
    if not claims:
        return CriticReport(1.0, 1.0, [], 1.0)
    passage_tokens = [set(tokenize(p.text + " " + p.title)) for p in passages]
    supported, cited, unsupported = 0, 0, []
    for claim in claims:
        toks = set(tokenize(CITE.sub("", claim)))
        refs = [int(n) for n in CITE.findall(claim)]
        if refs:
            cited += 1
        candidates = [passage_tokens[n - 1] for n in refs if 0 < n <= len(passage_tokens)] or passage_tokens
        best = max((len(toks & pt) / len(toks) for pt in candidates), default=0.0) if toks else 0.0
        if best >= SUPPORT_THRESHOLD:
            supported += 1
        else:
            unsupported.append(claim)
    groundedness = supported / len(claims)
    coverage = cited / len(claims)
    score = 0.7 * groundedness + 0.3 * coverage
    if judge is not None:
        score = 0.5 * score + 0.5 * float(judge(answer, passages))
    return CriticReport(groundedness, coverage, unsupported, score)
