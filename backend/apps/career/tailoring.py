"""The tailored version of a reviewed résumé: start it, decide on its changes, export it, rate it.

Starting puts the review back into the queue with a second set of stages (services.run_review). After that no
worker is involved: the run waits for the member, however long that takes, and the decisions are applied here
in the request, by code (agent_runtime/career/finalize.py). They can be changed until the review expires.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from agent_runtime.career import finalize, personal
from agent_runtime.career.pipeline import facts_in, sources_from
from agent_runtime.career.redact import Vault
from agent_runtime.career.render import (
    Document,
    Exported,
    ExportFailed,
    Header,
    document,
    export_docx,
    export_pdf,
)
from agent_runtime.career.render.report import report_pdf
from agent_runtime.career.reward import reward
from agent_runtime.career.schemas import Decisions, Fact, FinalResume, RevisionPlan, Round
from apps.agent.runtime_factory import site_governor
from apps.core import outbox, quota
from apps.core.exceptions import DomainError

from . import learning, services
from .models import AttestedFact, ResumeReview, ReviewOutcome

MAX_FACTS = 60


def cfg() -> dict[str, Any]:
    return settings.CAREER_TAILORING


def can_start(review: ResumeReview) -> bool:
    return bool(
        cfg()["ENABLED"]
        and review.status == ResumeReview.Status.SUCCEEDED
        and "chair" in review.artifacts
        and "rewrite" not in review.artifacts
        and int(review.inputs.get("tailor_tries", 0)) < cfg()["MAX_TRIES"]
    )


def start(
    review: ResumeReview, *, attestations: list[dict], metrics: list[dict], allow_improvement: bool
) -> ResumeReview:
    """Save the member's answers as facts and queue the second part of the run."""
    c = cfg()
    if not c["ENABLED"] or not services.cfg()["ENABLED"]:
        raise DomainError("Résumé reviews are paused. Please try again later.", code="reviews_paused", status_code=503)
    if site_governor().headroom() < services.MIN_SPEND_HEADROOM:
        raise DomainError("Reviews are full for today. Try again tomorrow.", code="reviews_paused", status_code=503)
    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=review.user_id)
        review = ResumeReview.objects.select_for_update().select_related("user").get(pk=review.pk)
        if not can_start(review):
            raise DomainError("This review can't be tailored now.", code="cannot_tailor", status_code=409)
        if ResumeReview.objects.filter(user=review.user, status__in=ResumeReview.ACTIVE).exists():
            raise DomainError("A review is already running.", code="review_in_progress", status_code=409)
        if not quota.take("career.tailoring", limit=c["SITE_PER_DAY"]):
            raise DomainError("Reviews are full for today. Try again tomorrow.", code="reviews_paused", status_code=503)
        lines = _lines(review)
        answers = _save_answers(review, lines, attestations, metrics)
        usage = dict(review.usage or {})
        if review.phase == ResumeReview.Phase.REVIEW and "budget" in usage:
            usage["review_budget"] = usage.pop("budget")  # the second part has a budget of its own
        review.usage = usage
        facts = services.facts_for(review.user, lines)
        review.inputs = {
            **review.inputs,
            "facts": facts,
            "answers": answers,
            "tailor_tries": int(review.inputs.get("tailor_tries", 0)) + 1,
            # A second try keeps the first choice: the rounds already saved belong to it
            "choice": review.inputs.get("choice") or learning.choose(review, facts=len(facts)),
        }
        review.phase, review.status = ResumeReview.Phase.TAILOR, ResumeReview.Status.QUEUED
        review.allow_improvement = allow_improvement
        review.error_code, review.awaiting, review.recoveries = "", {}, 0
        review.queued_at, review.finished_at = timezone.now(), None
        review.save(
            update_fields=[
                "usage", "inputs", "phase", "status", "allow_improvement", "error_code", "awaiting", "recoveries",
                "queued_at", "finished_at",
            ]
        )  # fmt: skip
        services._enqueue(review.pk)
    return review


def _lines(review: ResumeReview) -> dict[str, str]:
    return dict(services.artifacts_of(review)["intake"].ir.bullets())


def _save_answers(
    review: ResumeReview, lines: dict[str, str], attestations: list[dict], metrics: list[dict]
) -> dict[str, int]:
    """Only answers to questions this review asked count, and only a "yes" becomes a fact. Returns how many of
    each there were: the only trace a "no" leaves."""
    plan = RevisionPlan.model_validate(review.artifacts["chair"])
    asked = {a.id: a for a in plan.attest_requests}
    numbers = {m.id: m for m in plan.metric_requests}
    counts = {"asked": len(asked), "yes": 0, "no": 0, "numbers_asked": len(numbers), "numbers": 0}
    for answer in attestations:
        question = asked.pop(answer["id"], None)
        if question is None:
            continue
        counts["yes" if answer["has"] else "no"] += 1
        if answer["has"]:
            save_answer(review, AttestedFact.Kind.SKILL, answer.get("detail", ""), keyword=question.keyword)
    for answer in metrics:
        request = numbers.pop(answer["id"], None)
        about = lines.get(request.target, "") if request is not None else ""
        if about and answer["text"].strip():
            counts["numbers"] += 1
            save_answer(review, AttestedFact.Kind.METRIC, answer["text"], about=about, question=request.question)
    return counts


def save_answer(
    review: ResumeReview, kind: str, text: str, *, keyword: str = "", about: str = "", question: str = ""
) -> None:
    """One fact per skill, and one per question asked about a line: answering again replaces the old answer."""
    keyword, question = keyword.strip()[:120], question.strip()[:300]
    mine = AttestedFact.objects.filter(user=review.user, kind=kind)
    match = mine.filter(keyword__iexact=keyword) if keyword else mine.filter(about=about, question=question)
    existing = match.first()
    if existing is not None:
        existing.text = text.strip()[:600] or existing.text
        existing.source, existing.review = AttestedFact.Source.ANSWER, review
        existing.save(update_fields=["text", "source", "review", "updated_at"])
        return
    _add_fact(review, kind=kind, keyword=keyword, about=about, question=question, text=text)


def _save_edits(review: ResumeReview, facts: list[Fact], lines: dict[str, str]) -> None:
    """What the member's own edits add. Deciding again starts over, so an edit they took back leaves nothing;
    an answer they gave to a question is never replaced by an edit."""
    AttestedFact.objects.filter(user=review.user, review=review, source=AttestedFact.Source.EDIT).delete()
    for f in facts:
        if f.keyword and AttestedFact.objects.filter(user=review.user, keyword__iexact=f.keyword[:120]).exists():
            continue
        about = "" if f.keyword else lines.get(f.target, "")
        _add_fact(
            review, kind=f.kind, keyword=f.keyword[:120], about=about, text=f.text, source=AttestedFact.Source.EDIT
        )


def _add_fact(review: ResumeReview, **fields: Any) -> None:
    if AttestedFact.objects.filter(user=review.user).count() >= MAX_FACTS:
        raise DomainError("You have saved the most facts allowed. Delete some first.", code="too_many_facts")
    fields["text"] = fields["text"].strip()[:600]
    AttestedFact.objects.create(user=review.user, review=review, **fields)


# -- decisions ------------------------------------------------------------------------------------
def can_decide(review: ResumeReview) -> bool:
    waiting = review.status == ResumeReview.Status.AWAITING_USER and review.awaiting.get("reason") == "changes"
    return "rewrite" in review.artifacts and (waiting or "confirm" in review.artifacts)


def decide(review: ResumeReview, decisions: Decisions, header: dict[str, Any] | None = None) -> ResumeReview:
    """`header`: the name and contact lines for the export; the first line of an upload is not always the name."""
    with transaction.atomic():
        review = ResumeReview.objects.select_for_update().select_related("user").get(pk=review.pk)
        if not can_decide(review):
            raise DomainError("This review is not waiting for you.", code="not_awaiting", status_code=409)
        a = services.artifacts_of(review)
        sources = sources_from(a, facts_in(review.inputs))
        final = finalize.finalize(a["intake"].ir, a["analyze_jd"], a["select"], a["rewrite"], sources, decisions)
        _save_edits(review, final.new_facts, sources.bullets)
        if header is not None:
            vault = vault_of(review)
            fields = [header["name"], *header["lines"]]
            vault.header = [clean for line in fields if (clean := personal.strip(line.strip(), bare=True)[0])]
            review.contacts = vault.model_dump_json()
        review.artifacts = {**review.artifacts, "confirm": final.model_dump(mode="json")}
        review.reward = _reward(review, a, final)
        review.status, review.awaiting = ResumeReview.Status.SUCCEEDED, {}
        review.finished_at = review.finished_at or timezone.now()
        review.save(update_fields=["artifacts", "contacts", "reward", "status", "awaiting", "finished_at"])
        if learning.learns_from(review):
            outbox.publish("career.learn", str(review.pk))
    return review


def _rounds(review: ResumeReview) -> list[Round]:
    names = sorted(k for k in review.artifacts if re.fullmatch(r"round_\d+", k))
    return [Round.model_validate(review.artifacts[k]) for k in names]


def _reward(review: ResumeReview, artifacts: dict[str, Any], final: FinalResume) -> dict[str, Any]:
    cost = sum(
        row.get("cost", 0.0) for row in review.usage.get("rows", []) if row.get("stage") in ("select", "rewrite")
    )
    return reward(artifacts["rewrite"], final, _rounds(review), cost=cost, weights=cfg()["REWARD"]).model_dump()


# -- contact details ---------------------------------------------------------------------------------
def vault_of(review: ResumeReview) -> Vault:
    vault = Vault.model_validate_json(review.contacts) if review.contacts else Vault()
    # Older reviews may still carry unfiltered upload headers. Apply the same rule when restoring them.
    vault.header = [clean for line in vault.header if (clean := personal.strip(line, bare=True)[0])]
    return vault


# -- export --------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Download:
    data: bytes
    filename: str
    content_type: str


TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def final_document(review: ResumeReview) -> Document:
    if "confirm" not in review.artifacts:
        raise DomainError("Decide on the changes first.", code="not_ready", status_code=409)
    a = services.artifacts_of(review)
    final: FinalResume = a["confirm"]
    return document(a["intake"].ir, vault_of(review), texts=final.texts, hidden=set(final.hidden))


def _render(review: ResumeReview, kind: str) -> tuple[Document, Exported]:
    doc = final_document(review)
    try:
        return doc, (export_pdf if kind == "pdf" else export_docx)(doc)
    except ExportFailed as exc:
        raise DomainError(
            "The file could not be made in a form hiring systems can read.", code="export_failed", status_code=422
        ) from exc


def export(review: ResumeReview, kind: str) -> Download:
    if kind == "report":
        if "chair" not in review.artifacts:
            raise DomainError("This review has not finished.", code="not_ready", status_code=409)
        result = services.result_for(review)
        data = report_pdf(result, lang=review.lang, job_title=review.job_title, sample=review.is_sample)
        return Download(data, "resume-review.pdf", TYPES["pdf"])
    doc, out = _render(review, kind)
    return Download(out.data, f"{_file_stem(doc.header)}.{kind}", TYPES[kind])


def _file_stem(header: Header) -> str:
    ascii_name = unicodedata.normalize("NFKD", header.name).encode("ascii", "ignore").decode()
    words = re.findall(r"[A-Za-z0-9]+", ascii_name)[:4]
    return "-".join([*words, "Resume"]) if words else "Resume"


def read_as_hiring_system(review: ResumeReview) -> dict[str, Any]:
    """The text a hiring system extracts from the PDF, and whether every field came through."""
    _, out = _render(review, "pdf")
    return {
        "text": out.check.text,
        "recovered": round(out.check.recovered, 3),
        "in_order": out.check.in_order,
        "missing": out.check.missing,
        "pages": out.pages,
    }


# -- feedback -------------------------------------------------------------------------------------------
def rate(review: ResumeReview, rating: int, comment: str) -> None:
    if review.status != ResumeReview.Status.SUCCEEDED:
        raise DomainError("This review has not finished.", code="not_ready", status_code=409)
    review.rating, review.comment = rating, comment.strip()
    review.save(update_fields=["rating", "comment"])


def record_outcome(review: ResumeReview) -> int:
    """Called when a review expires. Keeps counts and scores if the member allowed it; never any text."""
    if not review.allow_improvement or not review.reward or review.is_sample:
        return 0
    a = services.artifacts_of(review)
    tailored, final, gap = a["rewrite"], a["confirm"], a["gap"]
    rounds = _rounds(review)
    flags: dict[str, int] = {}
    for r in rounds:
        for f in r.gates.flags:
            flags[f.kind] = flags.get(f.kind, 0) + 1
    usage = review.usage or {}
    ReviewOutcome.objects.create(
        features={
            "job_family": a["analyze_jd"].job_family,
            "lang": review.lang,
            "lines": len(a["intake"].ir.bullets()),
            "requirements": len(gap.items),
            "gaps": sum(1 for i in gap.items if i.bucket == "gap"),
            "fit": a["fit"].verdict,
            "facts": len(review.inputs.get("facts") or []),
        },
        config={
            "rubric": a["panel"].rubric_version,
            "choice": learning.public_choice(review.inputs.get("choice") or {}),
            "models": sorted({row.get("model", "") for row in usage.get("rows", [])}),
            "prompts": sorted({row.get("prompt", "") for row in usage.get("rows", [])}),
        },
        results={
            "rounds": len(rounds),
            "stop": tailored.stop,
            "flags": flags,
            "audits": {x.role: x.verdict for x in tailored.audits},
            "offered": len(tailored.changes),
            "accepted": final.accepted,
            "edited": final.edited,
            "rejected": final.rejected,
            "ats_before": tailored.gates.ats_before.overall,
            "ats_after": final.ats.overall,
            "cost": usage.get("cost", 0.0),
            "reward": review.reward,
        },
        reward=review.reward.get("value"),
        rating=review.rating,
        month=timezone.localtime(review.created_at).date().replace(day=1),
    )
    return 1
