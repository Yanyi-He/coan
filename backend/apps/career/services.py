"""Creating, running, continuing and deleting résumé reviews.

Cost protection comes first: login with a verified email, one active review per member, a daily
quota per member, a site-wide daily cap and a kill switch (settings.CAREER_REVIEWS), and a hard budget
of model calls, tokens and seconds on every run.
"""

from __future__ import annotations

import logging
from datetime import datetime, time, timedelta
from typing import Any

from celery.exceptions import SoftTimeLimitExceeded
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from agent_runtime.career.pipeline import STAGES, report
from agent_runtime.career.text import for_member
from agent_runtime.harness import Budget, BudgetExceeded, RunContext, StageFailed, execute
from apps.agent.runtime_factory import get_llm
from apps.core.exceptions import DomainError

from .models import ResumeReview
from .store import DjangoRunStore

log = logging.getLogger(__name__)
STALL_MINUTES = 15


def cfg() -> dict[str, Any]:
    return settings.CAREER_REVIEWS


def _start_of_today() -> datetime:
    return timezone.make_aware(datetime.combine(timezone.localdate(), time.min))


def create_review(*, user: Any, upload: Any, jd_text: str, job: Any, lang: str) -> ResumeReview:
    c = cfg()
    if not c["ENABLED"]:
        raise DomainError("Résumé reviews are paused. Please try again later.", code="reviews_paused", status_code=503)
    if not user.is_email_verified:
        raise DomainError(
            "Verify your email address before requesting a review.", code="email_unverified", status_code=403
        )
    ext = upload.name.rsplit(".", 1)[-1].lower()
    with transaction.atomic():
        # Lock the member's row so two simultaneous requests cannot both pass the quota checks.
        get_user_model().objects.select_for_update().get(pk=user.pk)
        mine = ResumeReview.objects.filter(user=user)
        if mine.filter(status__in=ResumeReview.ACTIVE).exists():
            raise DomainError("A review is already running.", code="review_in_progress", status_code=409)
        today = _start_of_today()
        if mine.filter(created_at__gte=today).count() >= c["PER_DAY"]:
            raise DomainError(
                "You have used today's reviews. Try again tomorrow.", code="quota_exceeded", status_code=429
            )
        if ResumeReview.objects.filter(created_at__gte=today).count() >= c["SITE_PER_DAY"]:
            raise DomainError("Reviews are full for today. Try again tomorrow.", code="reviews_paused", status_code=503)
        review = ResumeReview.objects.create(
            user=user,
            lang=lang if lang in ("zh", "en") else "zh",
            job=job,
            job_title=job.title if job else "",
            jd_text=jd_text,
            file_ext=f".{ext}",
            expires_at=timezone.now() + timedelta(days=c["RETENTION_DAYS"]),
        )
        review.resume_file.save(f"upload.{ext}", upload, save=True)
        transaction.on_commit(lambda: _enqueue(review.pk))
    return review


def _enqueue(review_id: Any) -> None:
    from .tasks import run_review

    run_review.delay(str(review_id))


def continue_review(review: ResumeReview) -> ResumeReview:
    """The member chose to go on after a "far" fit."""
    with transaction.atomic():
        review = ResumeReview.objects.select_for_update().get(pk=review.pk)
        if review.status != ResumeReview.Status.AWAITING_USER or review.awaiting.get("reason") != "far_fit":
            raise DomainError("This review is not waiting for you.", code="not_awaiting", status_code=409)
        review.inputs = {**review.inputs, "continue_if_far": True}
        review.status, review.awaiting = ResumeReview.Status.QUEUED, {}
        review.save(update_fields=["inputs", "status", "awaiting"])
        transaction.on_commit(lambda: _enqueue(review.pk))
    return review


def delete_review(review: ResumeReview) -> None:
    if review.resume_file:
        review.resume_file.delete(save=False)
    review.delete()


def _claim(review_id: str) -> ResumeReview | None:
    with transaction.atomic():
        review = (
            ResumeReview.objects.select_for_update(skip_locked=True)
            .filter(pk=review_id, status=ResumeReview.Status.QUEUED)
            .first()
        )
        if review is None:
            return None
        review.status = ResumeReview.Status.RUNNING
        review.started_at = review.started_at or timezone.now()
        review.save(update_fields=["status", "started_at"])
        return review


def run_review(review_id: str) -> str | None:
    review = _claim(review_id)
    if review is None:
        return None
    c = cfg()
    store = DjangoRunStore(review)
    review.is_sample = not getattr(get_llm("strong"), "available", True)

    def read_resume() -> tuple[bytes, str]:
        with review.resume_file.open("rb") as f:
            return f.read(), f"resume{review.file_ext}"

    ctx = RunContext(
        store=store,
        llm_for=get_llm,
        budget=Budget(max_calls=c["MAX_CALLS"], max_tokens=c["MAX_TOKENS"], max_seconds=c["MAX_SECONDS"]),
        lang=review.lang,
        inputs={
            **review.inputs,
            "jd_text": review.jd_text,
            "job_title": review.job_title,
            "scoring_runs": c["SCORING_RUNS"],
            "parallelism": c["PARALLELISM"],
        },
        resources={"read_resume": read_resume} if review.resume_file else {},
    )
    status, error, awaiting = ResumeReview.Status.FAILED, "", {}
    try:
        outcome = execute(ctx, STAGES)
    except BudgetExceeded as exc:
        error = f"budget_{exc.what}"
    except StageFailed as exc:
        error = exc.code
    except SoftTimeLimitExceeded:
        error = "timeout"
    except Exception:
        log.exception("résumé review %s failed", review.pk)
        error = "internal_error"
    else:
        if outcome.status == "awaiting_user":
            status, awaiting = ResumeReview.Status.AWAITING_USER, {"reason": outcome.reason, **outcome.payload}
        else:
            status = ResumeReview.Status.SUCCEEDED
    store.emit(f"run.{'failed' if status == ResumeReview.Status.FAILED else status}", {"error": error} if error else {})
    store.flush()
    if review.resume_file and ("intake" in review.artifacts or status == ResumeReview.Status.FAILED):
        # The parsed, redacted résumé is all later stages need; the original file is not kept.
        review.resume_file.delete(save=False)
    review.status, review.error_code, review.awaiting = status, error, awaiting
    review.finished_at = timezone.now() if status != ResumeReview.Status.AWAITING_USER else None
    review.save(update_fields=["status", "error_code", "awaiting", "finished_at", "is_sample", "resume_file"])
    return status


def result_for(review: ResumeReview) -> dict[str, Any]:
    artifacts = {
        s.name: s.output.model_validate(review.artifacts[s.name]) for s in STAGES if s.name in review.artifacts
    }
    return for_member(report(artifacts), lang=review.lang)


def purge() -> dict[str, int]:
    """Delete expired reviews, and fail runs that stopped making progress (a worker died)."""
    now = timezone.now()
    expired = 0
    for review in ResumeReview.objects.filter(expires_at__lt=now).iterator():
        delete_review(review)
        expired += 1
    stalled = ResumeReview.objects.filter(
        status=ResumeReview.Status.RUNNING, started_at__lt=now - timedelta(minutes=STALL_MINUTES)
    ).update(status=ResumeReview.Status.FAILED, error_code="stalled", finished_at=now)
    stuck = ResumeReview.objects.filter(
        status=ResumeReview.Status.QUEUED, created_at__lt=now - timedelta(hours=1)
    ).update(status=ResumeReview.Status.FAILED, error_code="stalled", finished_at=now)
    return {"expired": expired, "stalled": stalled + stuck}
