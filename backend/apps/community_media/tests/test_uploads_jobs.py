import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from django.db import connection
from django.utils import timezone

from apps.community_media import jobs, uploads
from apps.community_media.models import OutboxEvent, ProcessingJob, UploadSession, VideoState
from apps.core.exceptions import Conflict

METADATA = {"title": "Neighbourhood walk", "description": "", "language": "en", "category": "community",
            "source_bytes": 100, "content_type": "video/mp4"}
PARTS = [{"number": 1, "etag": '"part-etag"'}]


def result(claim, store):
    prefix = claim["output_prefix"]
    store.objects.update({prefix + name: {"ContentLength": 100} for name in ["master.m3u8", "poster.jpg"]})
    return {"output_prefix": prefix, "duration_ms": 3000, "width": 640, "height": 360,
            "renditions": [{"name": "360p", "width": 640, "height": 360, "bandwidth": 800000}],
            "quality": {"source_sha256": "a" * 64, "warnings": []}}


@pytest.mark.django_db
def test_start_and_completion_are_idempotent(make_user, store):
    user = make_user()
    first = uploads.start_upload(user, "same-request-0001", METADATA, store)
    again = uploads.start_upload(user, "same-request-0001", METADATA, store)
    assert first.pk == again.pk and store.begins == 1
    with pytest.raises(Conflict):
        uploads.start_upload(user, "same-request-0001", {**METADATA, "title": "Different"}, store)
    uploads.complete_upload(user, first.pk, PARTS, store)
    uploads.complete_upload(user, first.pk, PARTS, store)
    assert store.completions == 1
    assert ProcessingJob.objects.count() == 1
    assert OutboxEvent.objects.count() == 1


@pytest.mark.django_db
def test_completion_recovers_storage_success_before_db_commit(make_user, store):
    user = make_user()
    upload = uploads.start_upload(user, "recover-request-01", METADATA, store)
    store.objects[upload.video.source_key] = {"ContentLength": 100, "ETag": '"already-finished"'}
    video = uploads.complete_upload(user, upload.pk, PARTS, store)
    assert video.state == VideoState.QUEUED
    assert store.completions == 0


@pytest.mark.django_db
def test_abort_cannot_create_processing_job(make_user, store):
    user = make_user()
    upload = uploads.start_upload(user, "abort-request-001", METADATA, store)
    uploads.abort_upload(user, upload.pk, store)
    uploads.abort_upload(user, upload.pk, store)
    with pytest.raises(Conflict):
        uploads.complete_upload(user, upload.pk, PARTS, store)
    assert ProcessingJob.objects.count() == 0


@pytest.mark.django_db
def test_old_worker_cannot_publish_after_reclaim(make_user, store):
    user = make_user()
    upload = uploads.start_upload(user, "lease-request-001", METADATA, store)
    uploads.complete_upload(user, upload.pk, PARTS, store)
    job = ProcessingJob.objects.get()
    old = jobs.claim_job(job.id)
    assert old["acquired"]
    assert not jobs.claim_job(job.id)["acquired"]
    ProcessingJob.objects.filter(pk=job.id).update(lease_expires_at=timezone.now() - timedelta(seconds=1))
    assert jobs.recover_jobs() == 1
    ProcessingJob.objects.filter(pk=job.id).update(available_at=timezone.now() - timedelta(seconds=1))
    new = jobs.claim_job(job.id)
    assert new["lease_version"] > old["lease_version"]
    with pytest.raises(Conflict):
        jobs.finish_job(job.id, old["lease_version"], result(old, store), store)
    jobs.finish_job(job.id, new["lease_version"], result(new, store), store)
    jobs.finish_job(job.id, new["lease_version"], result(new, store), store)
    upload.video.refresh_from_db()
    assert upload.video.state == VideoState.READY
    assert upload.video.output_prefix == new["output_prefix"]


@pytest.mark.django_db
def test_expired_lease_rejects_heartbeat_and_completion(make_user, store):
    user = make_user()
    upload = uploads.start_upload(user, "expire-request-01", METADATA, store)
    uploads.complete_upload(user, upload.pk, PARTS, store)
    job = ProcessingJob.objects.get()
    claim = jobs.claim_job(job.id)
    ProcessingJob.objects.filter(pk=job.id).update(lease_expires_at=timezone.now() - timedelta(seconds=1))
    with pytest.raises(Conflict):
        jobs.heartbeat(job.id, claim["lease_version"])
    with pytest.raises(Conflict):
        jobs.finish_job(job.id, claim["lease_version"], result(claim, store), store)


@pytest.mark.django_db
def test_processing_retry_budget_ends_in_dead_letter(make_user, store):
    user = make_user()
    upload = uploads.start_upload(user, "failed-request-01", METADATA, store)
    uploads.complete_upload(user, upload.pk, PARTS, store)
    job = ProcessingJob.objects.get()
    for _ in range(3):
        ProcessingJob.objects.filter(pk=job.id).update(available_at=timezone.now() - timedelta(seconds=1))
        claim = jobs.claim_job(job.id)
        jobs.fail_job(job.id, claim["lease_version"], "invalid_container")
    job.refresh_from_db()
    assert job.state == ProcessingJob.State.FAILED
    assert OutboxEvent.objects.filter(topic="coan.media.deadletter.v1").count() == 1
    assert not jobs.claim_job(job.id)["acquired"]


@pytest.mark.django_db(transaction=True)
def test_concurrent_upload_completion_creates_one_job(make_user, store):
    user = make_user()
    upload = uploads.start_upload(user, "parallel-request-1", METADATA, store)

    def complete(_):
        try:
            try:
                uploads.complete_upload(user, upload.pk, PARTS, store)
                return "done"
            except Conflict as exc:
                assert exc.code == "upload_in_progress"
                return "busy"
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(complete, range(16)))
    assert "done" in outcomes
    assert ProcessingJob.objects.count() == 1
    assert OutboxEvent.objects.count() == 1
    assert store.completions == 1
