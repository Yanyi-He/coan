"""Rubrics are data (rubrics/*.yaml): the recruiter, hiring manager and coach are shared by every job
family; the peer practitioner changes with the family. The combined version is recorded on each run."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel

DIR = Path(__file__).parent / "rubrics"
FAMILIES = ("it", "engineering", "business", "admin", "other")


class Reviewer(BaseModel):
    role: str
    title: str
    focus: str
    dimensions: dict[str, dict[int, str]]

    def anchors(self) -> str:
        lines = []
        for name, levels in self.dimensions.items():
            lines.append(f"- {name}")
            lines.extend(f"    {level}: {text}" for level, text in sorted(levels.items()))
        return "\n".join(lines)


class Rubric(BaseModel):
    family: str
    version: str
    reviewers: list[Reviewer]


@lru_cache
def load(family: str) -> Rubric:
    family = family if family in FAMILIES else "other"
    common = yaml.safe_load((DIR / "common.yaml").read_text(encoding="utf-8"))
    peer = yaml.safe_load((DIR / f"{family}.yaml").read_text(encoding="utf-8"))
    reviewers = [Reviewer(role=role, **spec) for role, spec in common["reviewers"].items()]
    reviewers.append(Reviewer(role="peer", **peer["peer"]))
    return Rubric(family=family, version=f"common@{common['version']}+{family}@{peer['version']}", reviewers=reviewers)
