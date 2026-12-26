"""Artifacts of each stage (docs/AGENT-PLATFORM.md §7.6).

Models produce JDAnalysis, the semantic part of GapAnalysis, Review, RevisionPlan, relevance scores,
rewritten lines, entailment verdicts and the final read; the rest (ResumeIR parsing checks, gap buckets,
fit, ATS, writing, which lines stay, every gate, totals) is computed in code.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from .personal import Kind as PersonalKind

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
    matched_by: Literal["exact", "alias", "semantic", "attested", "none"] = "none"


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

    @field_validator("priority", mode="before")
    @classmethod
    def ranked_items_share_the_last_level(cls, value: Any) -> Any:
        """Models often rank ten items 1 to 10. The order is what matters, so 6 and beyond count as 5: asking for
        the whole plan again over this cost more than a third of a run."""
        return min(value, 5) if isinstance(value, int) else value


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
    personal: list[PersonalKind] = Field(default_factory=list)  # kinds of personal details that were left out


class PanelResult(BaseModel):
    rubric_version: str
    reviews: list[Review]
    ats: ATSReport
    writing: WritingReport


# -- facts the member confirmed ----------------------------------------------------------------
class Fact(BaseModel):
    """Something the member told us in their own words. Together with the résumé it is all a rewrite may use."""

    id: str  # "fact:<n>", citable as support
    kind: Literal["skill", "metric", "detail"]
    keyword: str = ""  # for a skill: the posting's word for it
    question: str = ""  # what we asked: "About 40" says nothing without it
    text: str = ""
    target: str = ""  # for a metric: the path of the line it belongs to


# -- select -----------------------------------------------------------------------------------
class RelevanceScore(BaseModel):
    path: str
    relevance: float = Field(ge=0, le=1)


class RelevanceReply(BaseModel):
    scores: list[RelevanceScore]


Decision = Literal["keep", "condense", "hide"]


class BulletChoice(BaseModel):
    path: str
    relevance: float
    decision: Decision
    source: Literal["llm", "keyword_fallback"]


class Selection(BaseModel):
    bullets: list[BulletChoice]
    pages_before: int = 1
    pages_after: int = 1

    def with_decision(self, decision: Decision) -> list[str]:
        return [b.path for b in self.bullets if b.decision == decision]


# -- rewrite -----------------------------------------------------------------------------------
class DraftChange(BaseModel):
    """What the rewriter returns for one line. It addresses the line by path; code applies the change."""

    path: str = Field(description="The id of the line, exactly as written in the résumé.")
    revised: str = Field(description="The whole new line, without a bullet mark.")
    reason: str = Field(description="One short sentence for the member: what changed and why.")
    plan_item_ids: list[str] = Field(default_factory=list)
    support: list[str] = Field(
        default_factory=list, description="Ids of other lines, or fact ids, that this line now draws on."
    )


class RewriteReply(BaseModel):
    changes: list[DraftChange] = Field(default_factory=list, max_length=40)


class Change(BaseModel):
    id: str
    path: str
    original: str
    revised: str
    reason: str = ""
    plan_item_ids: list[str] = Field(default_factory=list)
    support: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list, description="Confirmed skills this change adds.")
    source: Literal["model", "code"] = "model"


# -- gates -------------------------------------------------------------------------------------
FlagKind = Literal[
    "protected",
    "new_number",
    "new_entity",
    "new_skill",
    "unsupported_claim",
    "lost_fact",
    "placement",
    "writing",
]


class TruthFlag(BaseModel):
    change_id: str
    path: str
    kind: FlagKind
    detail: str = ""
    action: Literal["dropped", "regenerated"] = "dropped"


class DroppedChange(BaseModel):
    """A rewrite that did not pass a gate, kept so that the member can see what was turned down and why."""

    path: str
    original: str
    revised: str
    kind: FlagKind
    detail: str = ""


class TitleChange(BaseModel):
    path: str
    original: str = Field(description="The job titles the résumé states.")
    revised: str = Field(description="The title the new text uses.")


class EntailmentItem(BaseModel):
    change_id: str
    supported: bool
    unsupported: str = Field(default="", description="The words that the sources do not support, if any.")


class EntailmentReply(BaseModel):
    items: list[EntailmentItem]


class GateReport(BaseModel):
    flags: list[TruthFlag] = Field(default_factory=list)
    checked: int = 0  # changes proposed this round
    first_pass: int = 0  # of those, passed every gate without a second try
    writing: WritingReport
    ats_before: ATSReport
    ats_after: ATSReport
    ats_drops: list[str] = Field(default_factory=list)
    title_changes: list[TitleChange] = Field(default_factory=list)
    passed: bool


# -- final read ----------------------------------------------------------------------------------
class AuditNote(BaseModel):
    target: str = Field(description='A line id, or "document".')
    issue: str


class AuditReply(BaseModel):
    verdict: Literal["advance", "maybe", "reject"]
    summary: str = Field(description="Two sentences: would this résumé go to the next round, and why.")
    strongest: list[str] = Field(default_factory=list, max_length=3, description="Line ids.")
    weakest: list[str] = Field(default_factory=list, max_length=3, description="Line ids.")
    would_probe: list[str] = Field(default_factory=list, max_length=4)
    notes: list[AuditNote] = Field(default_factory=list, max_length=6)


class Audit(AuditReply):
    role: Literal["hr", "hm"]


# -- the loop ------------------------------------------------------------------------------------
class Round(BaseModel):
    number: int
    changes: list[Change]  # everything that has passed so far, this round's changes included
    dropped: list[DroppedChange] = Field(default_factory=list)
    gates: GateReport
    audits: list[Audit]
    score: float


StopReason = Literal["passed", "max_rounds", "no_gain", "no_feedback"]


class RoundSummary(BaseModel):
    number: int
    score: float
    proposed: int
    accepted: int
    dropped: int
    verdicts: dict[str, str]


class Tailored(BaseModel):
    """The version offered to the member: the best round, not necessarily the last one."""

    changes: list[Change]
    dropped: list[DroppedChange] = Field(default_factory=list)
    gates: GateReport
    audits: list[Audit]
    rounds: list[RoundSummary]
    stop: StopReason
    unplaced_keywords: list[str] = Field(default_factory=list)
    questions: list[MetricRequest] = Field(default_factory=list)


# -- the member's decisions ------------------------------------------------------------------------
class ChangeDecision(BaseModel):
    change_id: str
    action: Literal["accept", "reject", "edit"]
    text: str = Field(default="", max_length=600)


class TitleDecision(BaseModel):
    path: str
    keep: bool


class Decisions(BaseModel):
    changes: list[ChangeDecision] = Field(default_factory=list, max_length=80)
    restored: list[str] = Field(default_factory=list, max_length=200)
    title_changes: list[TitleDecision] = Field(default_factory=list, max_length=20)


class EditWarning(BaseModel):
    """What a member's own edit adds beyond the résumé. They know their own history: shown, never blocked."""

    change_id: str
    kind: FlagKind
    detail: str


class FinalResume(BaseModel):
    """The version the member settled on. `texts` holds only the lines that differ from the résumé."""

    decisions: Decisions
    texts: dict[str, str] = Field(default_factory=dict)
    hidden: list[str] = Field(default_factory=list)
    accepted: int = 0
    rejected: int = 0
    edited: int = 0
    warnings: list[EditWarning] = Field(default_factory=list)
    new_facts: list[Fact] = Field(default_factory=list)
    ats: ATSReport
    writing: WritingReport
    pages: int = 1
