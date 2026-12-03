"""Resumable uploads with short operation leases; storage I/O stays outside DB locks."""

import hashlib
import json
import math
import uuid
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.core.exceptions import Conflict, DomainError

from .config import option
from .events import enqueue
from .models import ProcessingJob, UploadSession, Video, VideoState
from .storage import ObjectStore

ACTIVE = [VideoState.INITIALIZING, VideoState.UPLOADING, VideoState.QUEUED, VideoState.PROCESSING]


def fingerprint(body):
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def _claim_operation(upload):
    now = timezone.now()
    if upload.operation_expires_at and upload.operation_expires_at > now:
        raise Conflict("The upload is being updated. Try again shortly.", code="upload_in_progress")
    token = uuid.uuid4()
    upload.operation_token = token
    upload.operation_expires_at = now + timedelta(seconds=60)
    upload.save(update_fields=["operation_token", "operation_expires_at", "updated_at"])
    return token


def start_upload(user, key, metadata, store=None):
    store = store or ObjectStore()
    digest = fingerprint(metadata)
    with transaction.atomic():
        # Only admission for this creator is serialized, never the whole upload or the whole site.
        get_user_model().objects.select_for_update().get(pk=user.pk)
        upload = UploadSession.objects.select_related("video").filter(creator=user, idempotency_key=key).first()
        if upload:
            if upload.fingerprint != digest:
                raise Conflict("This idempotency key was used for another upload.", code="idempotency_conflict")
            if upload.aborted_at:
                raise Conflict("This upload was cancelled. Start a new upload.", code="upload_closed")
            if upload.expires_at <= timezone.now():
                raise Conflict("This upload expired. Start a new upload.", code="upload_expired")
            if upload.upload_id or upload.completed_at:
                return upload
        else:
            if Video.objects.filter(creator=user, state__in=ACTIVE).count() >= option("MAX_ACTIVE_UPLOADS"):
                raise DomainError(
                    "Finish an active upload before starting another.", code="upload_capacity", status_code=429
                )
            video_id = uuid.uuid4()
            fields = {k: v for k, v in metadata.items() if k != "content_type"}
            video = Video.objects.create(id=video_id, creator=user, source_key=f"sources/{video_id}/original", **fields)
            upload = UploadSession.objects.create(
                video=video,
                creator=user,
                idempotency_key=key,
                fingerprint=digest,
                content_type=metadata["content_type"],
                part_size=option("PART_SIZE"),
                expires_at=timezone.now() + timedelta(hours=24),
            )
        token = _claim_operation(upload)
    try:
        handle = store.begin(upload.video.source_key, upload.content_type)
    except Exception:
        UploadSession.objects.filter(pk=upload.pk, operation_token=token).update(operation_expires_at=timezone.now())
        raise
    with transaction.atomic():
        locked = UploadSession.objects.select_for_update().get(pk=upload.pk)
        if locked.operation_token != token or locked.aborted_at:
            # This handle is an orphan; the bucket lifecycle removes it. It cannot be finalized through the API.
            raise Conflict("Upload initialization expired. Resume the upload.", code="upload_in_progress")
        locked.upload_id = handle
        locked.operation_expires_at = None
        locked.save(update_fields=["upload_id", "operation_expires_at", "updated_at"])
        Video.objects.filter(pk=upload.pk, state=VideoState.INITIALIZING).update(state=VideoState.UPLOADING)
    return UploadSession.objects.select_related("video").get(pk=upload.pk)


def owned_upload(user, video_id, *, writable=True):
    upload = get_object_or_404(UploadSession.objects.select_related("video"), pk=video_id, creator=user)
    if writable and (upload.aborted_at or upload.completed_at or upload.expires_at <= timezone.now()):
        raise Conflict("This upload is closed or expired.", code="upload_closed")
    if writable and not upload.upload_id:
        raise Conflict("Upload initialization is still in progress.", code="upload_in_progress")
    return upload


def upload_description(upload):
    return {
        "id": str(upload.pk),
        "state": upload.video.state,
        "part_size": upload.part_size,
        "part_count": math.ceil(upload.video.source_bytes / upload.part_size),
        "expires_at": upload.expires_at,
        "completed": bool(upload.completed_at),
        "aborted": bool(upload.aborted_at),
    }


def sign_parts(user, video_id, numbers, store=None):
    upload = owned_upload(user, video_id)
    total = math.ceil(upload.video.source_bytes / upload.part_size)
    if any(n < 1 or n > total for n in numbers):
        raise DomainError("Invalid part number.", code="invalid_part")
    store = store or ObjectStore()
    return [{"number": n, "url": store.part_url(upload, n)} for n in numbers]


def complete_upload(user, video_id, parts, store=None):
    store = store or ObjectStore()
    with transaction.atomic():
        upload = get_object_or_404(
            UploadSession.objects.select_for_update().select_related("video"), pk=video_id, creator=user
        )
        if upload.completed_at:
            return upload.video
        if upload.aborted_at or upload.expires_at <= timezone.now() or not upload.upload_id:
            raise Conflict("This upload is closed or not initialized.", code="upload_closed")
        expected = math.ceil(upload.video.source_bytes / upload.part_size)
        if [p["number"] for p in parts] != list(range(1, expected + 1)):
            raise DomainError("Supply all parts in ascending order.", code="invalid_parts")
        token = _claim_operation(upload)
    try:
        # HEAD also recovers a completed S3 multipart operation whose API response was lost.
        head = store.head(upload.video.source_key)
        if not head:
            store.complete(upload, parts)
            head = store.head(upload.video.source_key)
        if not head or head["ContentLength"] != upload.video.source_bytes:
            raise DomainError("The uploaded object has an unexpected size.", code="source_size_mismatch")
    except Exception:
        UploadSession.objects.filter(pk=video_id, operation_token=token).update(operation_expires_at=timezone.now())
        raise
    with transaction.atomic():
        locked = UploadSession.objects.select_for_update().get(pk=video_id)
        if locked.operation_token != token or locked.aborted_at:
            raise Conflict("Upload operation was superseded.", code="upload_in_progress")
        video = Video.objects.select_for_update().get(pk=video_id)
        if locked.completed_at:
            return video
        if video.state != VideoState.UPLOADING:
            raise Conflict("This video was withdrawn.", code="upload_closed")
        video.state = VideoState.QUEUED
        video.source_etag = head["ETag"]
        video.save(update_fields=["state", "source_etag", "updated_at"])
        job = ProcessingJob.objects.create(video=video, generation=video.generation)
        enqueue(job)
        locked.completed_at = timezone.now()
        locked.operation_expires_at = None
        locked.save(update_fields=["completed_at", "operation_expires_at", "updated_at"])
        return video


def abort_upload(user, video_id, store=None):
    store = store or ObjectStore()
    with transaction.atomic():
        upload = get_object_or_404(
            UploadSession.objects.select_for_update().select_related("video"), pk=video_id, creator=user
        )
        if upload.aborted_at:
            return
        if upload.completed_at:
            raise Conflict("This upload has already completed.", code="upload_closed")
        token = _claim_operation(upload)
    if upload.upload_id:
        try:
            store.abort(upload)
        except Exception:
            UploadSession.objects.filter(pk=video_id, operation_token=token).update(operation_expires_at=timezone.now())
            raise
    with transaction.atomic():
        upload = UploadSession.objects.select_for_update().get(pk=video_id, operation_token=token)
        upload.aborted_at = timezone.now()
        upload.operation_expires_at = None
        upload.save(update_fields=["aborted_at", "operation_expires_at", "updated_at"])
        Video.objects.filter(pk=video_id).update(state=VideoState.WITHDRAWN)
