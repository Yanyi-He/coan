"""Durable processing leases; every output commit is fenced by version and expiry."""

from datetime import timedelta

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.core.exceptions import Conflict

from .config import option
from .events import TOPIC_DEAD_LETTERS, TOPIC_LIFECYCLE, emit, enqueue
from .models import ProcessingJob, Video, VideoState
from .storage import ObjectStore


def _lease(job, version):
    if (
        job.state != ProcessingJob.State.PROCESSING
        or job.lease_version != version
        or not job.lease_expires_at
        or job.lease_expires_at <= timezone.now()
    ):
        raise Conflict("Processing lease is stale.", code="stale_lease")


def _fail(job, code):
    now = timezone.now()
    job.error_code = code
    job.lease_expires_at = None
    if job.attempts >= option("MAX_ATTEMPTS"):
        job.state = ProcessingJob.State.FAILED
        job.finished_at = now
        Video.objects.filter(pk=job.video_id, state__in=[VideoState.QUEUED, VideoState.PROCESSING]).update(
            state=VideoState.FAILED
        )
        emit(
            TOPIC_DEAD_LETTERS,
            job.video_id,
            "video.processing.exhausted",
            {
                "job_id": str(job.id),
                "video_id": str(job.video_id),
                "error_code": code,
                "attempts": job.attempts,
            },
        )
    else:
        job.state = ProcessingJob.State.QUEUED
        job.available_at = now + timedelta(seconds=min(300, 5 * 2 ** max(0, job.attempts - 1)))
        job.last_enqueued_at = now
        Video.objects.filter(pk=job.video_id, state=VideoState.PROCESSING).update(state=VideoState.QUEUED)
        enqueue(job)
    job.save()


@transaction.atomic
def claim_job(job_id):
    job = get_object_or_404(ProcessingJob.objects.select_for_update(), pk=job_id)
    video = Video.objects.select_for_update().get(pk=job.video_id)
    now = timezone.now()
    if (
        job.state in {ProcessingJob.State.SUCCEEDED, ProcessingJob.State.FAILED}
        or video.state not in {VideoState.QUEUED, VideoState.PROCESSING}
        or video.generation != job.generation
    ):
        return {"acquired": False}
    if job.state == ProcessingJob.State.PROCESSING and job.lease_expires_at and job.lease_expires_at > now:
        # Safe to ack this duplicate: the durable recovery sweep owns abandoned active leases.
        return {"acquired": False}
    if job.available_at > now:
        return {"acquired": False}
    if job.attempts >= option("MAX_ATTEMPTS"):
        _fail(job, "lease_expired")
        return {"acquired": False}
    job.attempts += 1
    job.lease_version += 1
    job.state = ProcessingJob.State.PROCESSING
    job.lease_expires_at = now + timedelta(seconds=option("LEASE_SECONDS"))
    job.save()
    video.state = VideoState.PROCESSING
    video.save(update_fields=["state", "updated_at"])
    return {
        "acquired": True,
        "job_id": str(job.id),
        "video_id": str(video.id),
        "lease_version": job.lease_version,
        "lease_seconds": option("LEASE_SECONDS"),
        "source_key": video.source_key,
        "source_etag": video.source_etag,
        "source_bytes": video.source_bytes,
        "output_prefix": f"processed/{video.id}/{job.id}/{job.lease_version}/",
        "max_duration_ms": option("MAX_DURATION_MS"),
    }


@transaction.atomic
def heartbeat(job_id, version):
    job = get_object_or_404(ProcessingJob.objects.select_for_update(), pk=job_id)
    _lease(job, version)
    if not Video.objects.filter(pk=job.video_id, state=VideoState.PROCESSING, generation=job.generation).exists():
        raise Conflict("The video is no longer processing.", code="stale_lease")
    job.lease_expires_at = timezone.now() + timedelta(seconds=option("LEASE_SECONDS"))
    job.save(update_fields=["lease_expires_at", "updated_at"])


def finish_job(job_id, version, result, store=None):
    job = get_object_or_404(ProcessingJob, pk=job_id)
    prefix = f"processed/{job.video_id}/{job.id}/{version}/"
    if result["output_prefix"] != prefix:
        raise Conflict("The output belongs to another processing attempt.", code="invalid_output")
    store = store or ObjectStore()
    # Do not hold locks across object storage calls.
    if not store.head(prefix + "master.m3u8") or not store.head(prefix + "poster.jpg"):
        raise Conflict("Required media artifacts are missing.", code="incomplete_output")
    with transaction.atomic():
        job = ProcessingJob.objects.select_for_update().get(pk=job_id)
        # A retried completion after a lost response is a harmless success.
        if job.state == ProcessingJob.State.SUCCEEDED and job.lease_version == version:
            return
        _lease(job, version)
        video = Video.objects.select_for_update().get(pk=job.video_id)
        if video.generation != job.generation or video.state != VideoState.PROCESSING:
            raise Conflict("The video is no longer processing.", code="stale_lease")
        video.state = VideoState.READY
        video.output_prefix = prefix
        for field in ["duration_ms", "width", "height", "renditions", "quality"]:
            setattr(video, field, result[field])
        video.save()
        job.state = ProcessingJob.State.SUCCEEDED
        job.finished_at = timezone.now()
        job.lease_expires_at = None
        job.error_code = ""
        job.save()
        emit(
            TOPIC_LIFECYCLE, video.id, "video.processing.completed", {"video_id": str(video.id), "job_id": str(job.id)}
        )


@transaction.atomic
def fail_job(job_id, version, code):
    job = get_object_or_404(ProcessingJob.objects.select_for_update(), pk=job_id)
    if job.lease_version == version and job.state in {ProcessingJob.State.QUEUED, ProcessingJob.State.FAILED}:
        return
    _lease(job, version)
    _fail(job, code)


def recover_jobs(limit=100):
    """Periodic repair is independent of Kafka offsets; several sweepers may run safely."""
    now = timezone.now()
    recovered = 0
    with transaction.atomic():
        jobs = list(
            ProcessingJob.objects.select_for_update(skip_locked=True)
            .filter(state=ProcessingJob.State.PROCESSING, lease_expires_at__lte=now)
            .order_by("lease_expires_at")[:limit]
        )
        for job in jobs:
            _fail(job, "lease_expired")
            recovered += 1
    with transaction.atomic():
        # Covers a consumed duplicate/early message and a relay outage without losing the durable job.
        queued = list(
            ProcessingJob.objects.select_for_update(skip_locked=True)
            .filter(
                state=ProcessingJob.State.QUEUED,
                available_at__lte=now,
                last_enqueued_at__lte=now - timedelta(minutes=2),
            )
            .order_by("available_at")[:limit]
        )
        for job in queued:
            enqueue(job)
            job.last_enqueued_at = now
            job.save(update_fields=["last_enqueued_at", "updated_at"])
            recovered += 1
    return recovered
