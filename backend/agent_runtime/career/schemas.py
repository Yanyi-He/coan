"""Artifacts of each stage (docs/AGENT-PLATFORM.md §7.6, minimal fields for S3a).

Models produce JDAnalysis, the semantic part of GapAnalysis, Review and RevisionPlan; the rest
(ResumeIR parsing checks, gap buckets, fit, ATS, writing, totals) is computed in code.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

JobFamily = Literal["it", "engineering", "business", "admin", "other"]


# -- résumé --------------------------------------------------------------------------------
class Bullet(BaseModel):
    id: str
    text: str


class Entry(BaseModel):
    id: str
    heading: str = ""
    org: str = ""
    location: str = ""
    start: str = ""
    end: str = ""
    bullets: list[Bullet] = Field(default_factory=list)


class Section(BaseModel):
    id: str
    kind: Literal["header", "summary", "experience", "education", "projects", "skills", "other"]
    title: str = ""
    entries: list[Entry] = Field(default_factory=list)


class ResumeIR(BaseModel):
    sections: list[Section]

    def bullets(self) -> list[tuple[str, str]]:
        """(path, text) for every bullet, e.g. ("experience[0].entries[1].bullets[2]", "...")."""
        out = []
        for si, s in enumerate(self.sections):
            for ei, e in enumerate(s.entries):
                for bi, b in enumerate(e.bullets):
                    out.append((f"{s.kind}[{si}].entries[{ei}].bullets[{bi}]", b.text))
        return out

    def text(self) -> str:
        parts = []
        for s in self.sections:
            parts.append(s.title)
            for e in s.entries:
                parts.extend([e.heading, e.org])
                parts.extend(b.text for b in e.bullets)
        return "\n".join(p for p in parts if p)


# -- job ----------------------------------------------------------------------------------
class Requirement(BaseModel):
    id: str
    kind: Literal["must", "nice"]
    text: str
    quote: str = Field(description="The exact words from the job description this requirement comes from.")
    keywords: list[str] = Field(default_factory=list, max_length=8)
    weight: int = Field(ge=1, le=3)
    weight_basis: Literal["wording", "structure", "estimate"]

    @model_validator(mode="after")
    def estimate_cannot_be_top_weight(self) -> Requirement:
        if self.weight_basis == "estimate" and self.weight == 3:
            raise ValueError("a requirement whose weight is only estimated cannot have weight 3")
        return self


class ScreenerPersona(BaseModel):
    who: str
    team_focus: str = ""
    seniority: str = ""


class JDAnalysis(BaseModel):
    title: str
    seniority: str = ""
    job_family: JobFamily
    requirements: list[Requirement] = Field(min_length=1, max_length=20)
    screener_persona: ScreenerPersona


# -- gap and fit ----------------------------------------------------------------------------
Bucket = Literal["has", "partial", "gap"]


class GapItem(BaseModel):
    requirement_id: str
    bucket: Bucket
    support: list[str] = Field(default_factory=list, description="Paths of bullets that support it.")
    matched_by: Literal["exact", "alias", "semantic", "none"] = "none"


class GapAnalysis(BaseModel):
    items: list[GapItem]


class SemanticMatch(BaseModel):
    requirement_id: str
    bucket: Literal["has", "partial"]
    support: list[str] = Field(min_length=1)
    reason: str = ""


class SemanticMatches(BaseModel):
    """The model may only upgrade a requirement, and only by pointing at supporting bullets."""

    matches: list[SemanticMatch] = Field(default_factory=list)


class FitVerdict(BaseModel):
    verdict: Literal["fit", "stretch", "far"]
    must_covered: int
    must_total: int
    missing_must: list[str] = Field(default_factory=list)


# -- panel ----------------------------------------------------------------------------------
class Score(BaseModel):
    dimension: str
    value: int = Field(ge=1, le=5)
    rationale: str
    refs: list[str] = Field(default_factory=list)


class Finding(BaseModel):
    id: str
    severity: Literal["high", "medium", "low"]
    target: str = Field(description='A bullet path, or "document".')
    issue: str
    suggestion: str
    evidence_quote: str = ""


class ReviewReply(BaseModel):
    """What one model reviewer returns in one scoring call."""

    scores: list[Score]
    findings: list[Finding] = Field(default_factory=list, max_length=8)
    would_interview: Literal["yes", "maybe", "no"] | None = None


class PanelScore(BaseModel):
    dimension: str
    value: int
    spread: int
    rationale: str
    refs: list[str] = Field(default_factory=list)


class Review(BaseModel):
    role: str
    rubric_version: str
    scores: list[PanelScore]
    findings: list[Finding]
    would_interview: Literal["yes", "maybe", "no"] | None = None
    runs: int


class ATSReport(BaseModel):
    keyword_match: float | None
    skills_coverage: float | None
    title_match: float | None
    section_completeness: float | None
    date_consistency: float | None
    overall: float
    missing_keywords: list[str] = Field(default_factory=list)


class WritingFinding(BaseModel):
    path: str
    rule: str
    level: Literal["hard", "soft"]
    excerpt: str


class WritingReport(BaseModel):
    findings: list[WritingFinding]
    score: float


# -- chair ---------------------------------------------------------------------------------
class PlanItem(BaseModel):
    id: str
    priority: int = Field(ge=1, le=5)
    target: str
    action: Literal["rewrite", "merge", "reorder", "remove", "add_detail"]
    rationale: str
    finding_ids: list[str] = Field(default_factory=list)


class AttestRequest(BaseModel):
    id: str
    requirement_id: str
    keyword: str
    question: str


class MetricRequest(BaseModel):
    id: str
    target: str
    question: str


class RevisionPlan(BaseModel):
    summary: str = Field(
        description="Two or three sentences for the member: overall verdict and the most important change."
    )
    items: list[PlanItem] = Field(max_length=12)
    attest_requests: list[AttestRequest] = Field(default_factory=list, max_length=6)
    metric_requests: list[MetricRequest] = Field(default_factory=list, max_length=6)

    @field_validator("items")
    @classmethod
    def unique_ids(cls, items: list[PlanItem]) -> list[PlanItem]:
        ids = [i.id for i in items]
        if len(ids) != len(set(ids)):
            raise ValueError("plan item ids must be unique")
        return items


# -- stage artifacts that bundle the parts above ----------------------------------------------
class Intake(BaseModel):
    ir: ResumeIR
    hidden_chars: int = 0
    truncated: bool = False


class PanelResult(BaseModel):
    rubric_version: str
    reviews: list[Review]
    ats: ATSReport
    writing: WritingReport
