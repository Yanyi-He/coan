"""Creating, running, continuing and deleting résumé reviews.

Cost protection comes first: login with a verified email, one active review per member, a daily quota
per member, a site-wide daily cap on reviews (atomic, apps.core.quota) and on model spend (shared with
every feature, apps.agent.spend), a kill switch (settings.CAREER_REVIEWS), and a hard budget of
requests, tokens and seconds on every run that carries over when the run continues.

Durable execution (docs/adr/0005-durable-runs.md): runs are published through the transactional
outbox, claimed with a fencing token (`attempt`), heartbeated while they run, and reconciled every two
minutes: a run whose worker went silent continues from its last finished stage on another worker, once.

A finished review can go on to a tailored version (apps/career/tailoring.py): the same row and the same
machinery with a second set of stages and a budget of its own.
"""

from __future__ import annotations

import logging
import os
import socket
import threading
from datetime import datetime, time, timedelta
from typing import Any

from celery.exceptions import SoftTimeLimitExceeded
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connection, connections, transaction
from django.db.models import Q
from django.utils import timezone

from agent_runtime.career.pipeline import STAGES, TAILOR_STAGES, report
from agent_runtime.career.redact import Vault
from agent_runtime.career.text import for_member
from agent_runtime.harness import Budget, BudgetExceeded, ModelUnavailable, RunContext, StageFailed, execute
from apps.agent.runtime_factory import get_client, price_table, site_governor
from apps.core import outbox, quota, tracing
from apps.core.exceptions import DomainError
from apps.core.text import redact_pii

from . import learning
from .models import ResumeReview
from .store import DjangoRunStore, LeaseLost

log = logging.getLogger(__name__)

HEARTBEAT_SECONDS = 15
LEASE_SECONDS = 90  # six missed heartbeats
REPUBLISH_AFTER = timedelta(minutes=5)  # queued this long: the message may be lost, publish it again
GIVE_UP_QUEUED = timedelta(hours=1)
# A review is refused up front when the site's model budget has less than this left for today
MIN_SPEND_HEADROOM = 0.05


def cfg() -> dict[str, Any]:
    return settings.CAREER_REVIEWS


def limits(review: ResumeReview) -> dict[str, Any]:
    """The budget settings of the phase the run is in."""
    return settings.CAREER_TAILORING if review.phase == ResumeReview.Phase.TAILOR else cfg()


def stages_of(review: ResumeReview) -> tuple[Any, ...]:
    return (*STAGES, *TAILOR_STAGES) if review.phase == ResumeReview.Phase.TAILOR else STAGES


def status_after_failure(review: ResumeReview) -> str:
    """The finished review stays readable when only the tailored version failed."""
    tailoring = review.phase == ResumeReview.Phase.TAILOR
    return ResumeReview.Status.SUCCEEDED if tailoring else ResumeReview.Status.FAILED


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
    if site_governor().headroom() < MIN_SPEND_HEADROOM:
        raise DomainError("Reviews are full for today. Try again tomorrow.", code="reviews_paused", status_code=503)
    ext = upload.name.rsplit(".", 1)[-1].lower()
    with transaction.atomic():
        # Lock the member's row so two simultaneous requests cannot both pass the member's checks.
        get_user_model().objects.select_for_update().get(pk=user.pk)
        mine = ResumeReview.objects.filter(user=user)
        if mine.filter(status__in=ResumeReview.ACTIVE).exists():
            raise DomainError("A review is already running.", code="review_in_progress", status_code=409)
        if mine.filter(created_at__gte=_start_of_today()).count() >= c["PER_DAY"]:
            raise DomainError(
                "You have used today's reviews. Try again tomorrow.", code="quota_exceeded", status_code=429
            )
        # Site-wide: one conditional UPDATE, so members in different requests cannot both take the last one.
        # Rolled back with the transaction if anything below fails.
        if not quota.take("career.reviews", limit=c["SITE_PER_DAY"]):
            raise DomainError("Reviews are full for today. Try again tomorrow.", code="reviews_paused", status_code=503)
        review = ResumeReview.objects.create(
            user=user,
            lang=lang if lang in ("zh", "en") else "zh",
            job=job,
            job_title=job.title if job else "",
            jd_text=jd_text,
            file_ext=f".{ext}",
            inputs={"facts": facts_for(user)},
            expires_at=timezone.now() + timedelta(days=c["RETENTION_DAYS"]),
            queued_at=timezone.now(),
        )
        review.resume_file.save(f"upload.{ext}", upload, save=True)
        _enqueue(review.pk)
    return review


def facts_for(user: Any, lines: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """The member's confirmed facts as the runtime reads them. A number is only usable next to the line it
    belongs to, so it is left out when the résumé (`lines`: path -> text) no longer has that line."""
    paths = {text: path for path, text in (lines or {}).items()}
    out = []
    for f in user.attested_facts.order_by("created_at"):
        if f.kind == f.Kind.METRIC and f.about not in paths:
            continue
        out.append(
            {
                "id": f"fact:{f.pk}",
                "kind": f.kind,
                "keyword": f.keyword,
                "question": f.question,
                "text": redact_pii(f.text),  # sent to the model
                "target": paths.get(f.about, "") if f.about else "",
            }
        )
    return out


def _enqueue(review_id: Any) -> None:
    """Publish through the outbox: sent if and only if the surrounding transaction commits."""
    outbox.publish("career.run_review", str(review_id))


def continue_review(review: ResumeReview) -> ResumeReview:
    """The member chose to go on after a "far" fit."""
    with transaction.atomic():
        review = ResumeReview.objects.select_for_update().get(pk=review.pk)
        if review.status != ResumeReview.Status.AWAITING_USER or review.awaiting.get("reason") != "far_fit":
            raise DomainError("This review is not waiting for you.", code="not_awaiting", status_code=409)
        review.inputs = {**review.inputs, "continue_if_far": True}
        review.status, review.awaiting, review.queued_at = ResumeReview.Status.QUEUED, {}, timezone.now()
        review.save(update_fields=["inputs", "status", "awaiting", "queued_at"])
        _enqueue(review.pk)
    return review


def delete_review(review: ResumeReview) -> None:
    if review.resume_file:
        review.resume_file.delete(save=False)
    review.delete()


def _worker_name() -> str:
    return f"{socket.gethostname()}:{os.getpid()}"[:120]


def _claim(review_id: str) -> ResumeReview | None:
    """QUEUED → RUNNING with a new fencing token. A duplicate message finds nothing to claim.

    The lock waits (no SKIP LOCKED): a claim that meets the reconciler mid-update must see its result."""
    with transaction.atomic():
        review = (
            ResumeReview.objects.select_for_update().filter(pk=review_id, status=ResumeReview.Status.QUEUED).first()
        )
        if review is None:
            return None
        now = timezone.now()
        review.status = ResumeReview.Status.RUNNING
        review.attempt += 1
        review.started_at = review.started_at or now
        review.claimed_at = review.heartbeat_at = now
        review.worker = _worker_name()
        review.save(update_fields=["status", "attempt", "started_at", "claimed_at", "heartbeat_at", "worker"])
        return review


class Heartbeat(threading.Thread):
    """Beats heartbeat_at while this worker holds the run. Stops beating once the attempt moved on."""

    def __init__(self, review_id: Any, attempt: int, interval: float = HEARTBEAT_SECONDS) -> None:
        super().__init__(name=f"heartbeat-{review_id}", daemon=True)
        self.review_id, self.attempt, self.interval = review_id, attempt, interval
        self.stopped = threading.Event()

    def run(self) -> None:
        try:
            while not self.stopped.wait(self.interval):
                beat = ResumeReview.objects.filter(
                    pk=self.review_id, attempt=self.attempt, status=ResumeReview.Status.RUNNING
                ).update(heartbeat_at=timezone.now())
                if not beat:
                    return
        except Exception:  # a missed beat is what the reconciler is for
            log.warning("career.heartbeat_failed", extra={"review": str(self.review_id)})
        finally:
            connection.close()

    def stop(self) -> None:
        self.stopped.set()


def run_review(review_id: str) -> str | None:
    review = _claim(review_id)
    if review is None:
        return None
    c, budget_of = cfg(), limits(review)
    budget = Budget.restore(
        (review.usage or {}).get("budget"),
        max_calls=budget_of["MAX_CALLS"],
        max_tokens=budget_of["MAX_TOKENS"],
        max_seconds=budget_of["MAX_SECONDS"],
    )
    store = DjangoRunStore(review, attempt=review.attempt, budget=budget)
    review.is_sample = review.is_sample or not getattr(get_client("strong"), "available", True)

    def read_resume() -> tuple[bytes, str]:
        with review.resume_file.open("rb") as f:
            return f.read(), f"resume{review.file_ext}"

    def keep_contacts(vault: Vault) -> None:
        store.guarded().update(contacts=vault.model_dump_json())

    # memo: JD analyses of site postings, shared across runs
    resources: dict[str, Any] = {"memo": cache, "keep_contacts": keep_contacts}
    if review.resume_file:
        resources["read_resume"] = read_resume
    ctx = RunContext(
        store=store,
        llm_for=get_client,
        budget=budget,
        lang=review.lang,
        inputs={
            **review.inputs,
            "jd_text": review.jd_text,
            "job_title": review.job_title,
            "jd_source": "posting" if review.job_id else "pasted",
            "scoring_runs": c["SCORING_RUNS"],
            "parallelism": c["PARALLELISM"],
            "warm_cache": c["WARM_CACHE"],
            **learning.preset_of(review).inputs(),
            "max_pages": settings.CAREER_TAILORING["MAX_PAGES"],
        },
        resources=resources,
        prices=price_table(),
        governor=site_governor(),
        feature="career",
        thread_exit=connections.close_all,
    )
    heartbeat = Heartbeat(review.pk, review.attempt)
    heartbeat.start()
    status, error, awaiting = status_after_failure(review), "", {}
    try:
        outcome = execute(ctx, stages_of(review))
    except LeaseLost:
        log.warning("career.lease_lost", extra={"review": str(review.pk), "attempt": review.attempt})
        return None
    except BudgetExceeded as exc:
        error = f"budget_{exc.what}"
    except ModelUnavailable:
        error = "model_unavailable"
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
    finally:
        heartbeat.stop()
    store.emit(
        f"run.{'failed' if error else status}",
        {"error": error, "phase": review.phase, "attempt": review.attempt, "recoveries": review.recoveries},
    )
    try:
        store.flush()
    except LeaseLost:
        return None
    if review.resume_file and ("intake" in review.artifacts or status == ResumeReview.Status.FAILED):
        # The parsed, redacted résumé is all later stages need; the original file is not kept.
        review.resume_file.delete(save=False)
    finished = timezone.now() if status != ResumeReview.Status.AWAITING_USER else None
    with transaction.atomic():
        if not store.guarded().update(
            status=status,
            error_code=error,
            awaiting=awaiting,
            finished_at=finished,
            is_sample=review.is_sample,
            resume_file=review.resume_file.name or "",
        ):
            return None
        if tracing.enabled():
            # A delayed task must export exactly this attempt, even after a member has continued the run.
            outbox.publish("career.export_trace", str(review.pk), first_seq=store.first_seq, last_seq=store.last_seq)
    log.info(
        "career.run_finished",
        extra={"review": str(review.pk), "status": status, "error": error, **budget.snapshot()},
    )
    return status


def result_for(review: ResumeReview) -> dict[str, Any]:
    return for_member(report(artifacts_of(review)), lang=review.lang)


def artifacts_of(review: ResumeReview) -> dict[str, Any]:
    return {
        s.name: s.output.model_validate(review.artifacts[s.name])
        for s in (*STAGES, *TAILOR_STAGES)
        if s.name in review.artifacts
    }


def _fail(review: ResumeReview, code: str, now: datetime) -> None:
    if review.resume_file:
        review.resume_file.delete(save=False)
    review.status, review.error_code, review.finished_at = status_after_failure(review), code, now
    review.attempt += 1  # fence off a stalled worker even when the run will not be requeued
    review.save(update_fields=["status", "error_code", "finished_at", "resume_file", "attempt"])


def _has_budget_left(review: ResumeReview) -> bool:
    c, spent = limits(review), (review.usage or {}).get("budget") or {}
    return (
        spent.get("requests", 0) < c["MAX_CALLS"]
        and spent.get("input_tokens", 0) + spent.get("output_tokens", 0) < c["MAX_TOKENS"]
        and spent.get("seconds", 0) < c["MAX_SECONDS"] - 60
    )


def reconcile(now: datetime | None = None) -> dict[str, int]:
    """Every two minutes (beat): resume or fail runs whose worker went silent; republish lost messages.

    Resuming bumps the fencing token at once, so the silent worker, should it wake up, can no longer
    write. The new worker continues from the last saved stage with the budget the run has left.
    """
    now = now or timezone.now()
    stale = now - timedelta(seconds=LEASE_SECONDS)
    resumed = failed = republished = 0
    with transaction.atomic():
        silent = ResumeReview.objects.select_for_update(skip_locked=True).filter(
            Q(heartbeat_at__lt=stale) | Q(heartbeat_at__isnull=True, started_at__lt=stale),
            status=ResumeReview.Status.RUNNING,
        )
        for review in silent:
            if review.recoveries < cfg()["MAX_RECOVERIES"] and _has_budget_left(review):
                review.status, review.queued_at = ResumeReview.Status.QUEUED, now
                review.attempt += 1
                review.recoveries += 1
                review.save(update_fields=["status", "queued_at", "attempt", "recoveries"])
                _enqueue(review.pk)
                resumed += 1
            else:
                _fail(review, "stalled", now)
                failed += 1
        waiting = ResumeReview.objects.select_for_update(skip_locked=True).filter(
            status=ResumeReview.Status.QUEUED, queued_at__lt=now - REPUBLISH_AFTER
        )
        for review in waiting:
            if review.queued_at and review.queued_at < now - GIVE_UP_QUEUED:
                _fail(review, "stalled", now)
                failed += 1
            else:
                _enqueue(review.pk)  # claims are idempotent, so a duplicate message is harmless
                republished += 1
    if resumed or failed or republished:
        log.warning("career.reconciled", extra={"resumed": resumed, "failed": failed, "republished": republished})
    return {"resumed": resumed, "failed": failed, "republished": republished}


def purge() -> dict[str, int]:
    """Delete expired reviews (nightly). Of a review whose member allowed it, the counts and scores stay."""
    from .tailoring import record_outcome

    expired = kept = 0
    due = ResumeReview.objects.filter(expires_at__lt=timezone.now())
    for pk in due.values_list("pk", flat=True).iterator():
        with transaction.atomic():
            # Keep the outcome and remove the live source in one commit. Two purge workers cannot
            # both archive the same decision, even if the first one stops during deletion.
            review = due.select_for_update().filter(pk=pk).first()
            if review is None:
                continue
            try:
                with transaction.atomic():
                    kept += record_outcome(review)
            except Exception:  # deleting on time is the promise; the counts are only nice to have
                log.exception("career.outcome_not_recorded", extra={"review": str(review.pk)})
            delete_review(review)
            expired += 1
    return {"expired": expired, "outcomes": kept}
