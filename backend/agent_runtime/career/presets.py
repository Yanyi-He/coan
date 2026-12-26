"""Tailoring presets: the ways a résumé may be rewritten, and what a run knows when one is picked
(docs/AGENT-PLATFORM.md §10).

Two questions the evaluations left open make a 2×2 design: is a second look worth its cost, and should the
rewriter touch every line or only those the panel asked about?

                       up to three rounds      one round
    every line         standard                single
    the plan's lines   focused                 focused_single

Whatever the preset, a member gets the same review, the same checks on every line and the same final read.
The choice is made when tailoring starts, because everything it depends on is known by then.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal, get_args

import numpy as np

from ..policy import Space
from .schemas import FitVerdict, GapAnalysis, Intake, JDAnalysis, JobFamily

Scope = Literal["all", "plan"]


@dataclass(frozen=True)
class Preset:
    loops: int  # rounds of feedback after the first
    scope: Scope

    def inputs(self) -> dict[str, Any]:
        return {"rewrite_loops": self.loops, "rewrite_scope": self.scope}


DEFAULT = "standard"
PRESETS: dict[str, Preset] = {
    "standard": Preset(loops=2, scope="all"),
    "single": Preset(loops=0, scope="all"),
    "focused": Preset(loops=2, scope="plan"),
    "focused_single": Preset(loops=0, scope="plan"),
}

FAMILIES: tuple[str, ...] = get_args(JobFamily)
SENIOR = re.compile(r"\b(senior|sr|lead|principal|staff|manager|director|head)\b|高级|资深|主管|经理", re.I)
ENTRY = re.compile(r"\b(junior|jr|entry|intern|graduate|trainee)\b|初级|应届|实习", re.I)
FEATURES: tuple[str, ...] = (
    "bias", *(f"family_{f}" for f in FAMILIES), "zh", "lines", "gaps", "facts", "stretch", "far", "senior", "entry",
)  # fmt: skip


def features(intake: Intake, jd: JDAnalysis, gap: GapAnalysis, fit: FitVerdict, *, lang: str, facts: int) -> np.ndarray:
    """Numbers between 0 and 1 about the run: no text, nothing that points at a person."""
    level = f"{jd.seniority} {jd.title}"
    values = {
        "bias": 1.0,
        f"family_{jd.job_family}": 1.0,
        "zh": float(lang == "zh"),
        "lines": min(1.0, len(intake.ir.bullets()) / 30),
        "gaps": min(1.0, sum(i.bucket == "gap" for i in gap.items) / 8),
        "facts": min(1.0, facts / 6),
        "stretch": float(fit.verdict == "stretch"),
        "far": float(fit.verdict == "far"),
        "senior": float(bool(SENIOR.search(level))),
        "entry": float(bool(ENTRY.search(level))),
    }
    return np.array([values.get(name, 0.0) for name in FEATURES])


# Before any data: a later round has rarely scored higher in evaluations, so nothing is favoured strongly
SPACE = Space(name="resume_tailor", arms=tuple(PRESETS), features=FEATURES)
