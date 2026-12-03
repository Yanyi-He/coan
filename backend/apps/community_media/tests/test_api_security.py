import uuid
from datetime import timedelta

import pytest
from django.utils import timezone
from django.contrib.auth.models import AnonymousUser
from rest_framework.test import APIClient

from apps.community_media import interactions, playback, telemetry
from apps.community_media.events import TOPIC_JOBS
from apps.community_media.models import OutboxEvent, PlaybackEvent, Video
from apps.community_media.outbox import acknowledge, claim_events
from apps.core.exceptions import DomainError


@pytest.mark.django_db
def test_upload_and_internal_endpoints_require_their_own_identity(make_user, make_video):
    client = APIClient()
    assert client.post("/api/v1/media/uploads", {}, format="json").status_code == 401
    user = make_user()
    client.force_authenticate(user=user)
    job_id = uuid.uuid4()
    assert client.post(f"/api/v1/media/internal/jobs/{job_id}/claim", {}, format="json").status_code == 403
    other = make_video()
    assert client.get(f"/api/v1/media/uploads/{other.id}").status_code == 404
    response = client.post("/api/v1/media/generation-requests", {}, format="json")
    assert response.status_code == 501
    assert response.data["error"]["code"] == "generation_not_enabled"
    assert OutboxEvent.objects.count() == 0


@pytest.mark.django_db
def test_review_is_required_and_can_be_revoked(make_user, make_video, staff, store):
    user = make_user()
    video = make_video(creator=user, state="ready", published_at=None)
    client = APIClient()
    assert client.get(f"/api/v1/media/videos/{video.id}").status_code == 404
    with pytest.raises(DomainError):
        playback.ticket(AnonymousUser(), video.id)
    interactions.transition_video(user, video.id, "submit")
    with pytest.raises(DomainError):
        interactions.transition_video(user, video.id, "approve")
    interactions.transition_video(staff, video.id, "approve")
    video.refresh_from_db()
    assert video.state == "published"
    ticket = playback.ticket(AnonymousUser(), video.id)["url"].split("ticket=")[1]
    response = playback.asset_response(video.id, "master.m3u8", ticket, store)
    assert response.status_code == 200 and b"?ticket=" in response.content
    response = playback.asset_response(video.id, "360p/seg_00000.ts", ticket, store)
    assert response.status_code == 302
    assert response["Location"].startswith("https://objects.example.invalid/")
    interactions.transition_video(staff, video.id, "remove", "Test removal")
    with pytest.raises(DomainError):
        playback.asset_response(video.id, "master.m3u8", ticket, store)


@pytest.mark.django_db
def test_worker_secret_fails_closed(make_user, settings):
    client = APIClient()
    endpoint = f"/api/v1/media/internal/jobs/{uuid.uuid4()}/claim"
    assert client.post(endpoint, {}, format="json", HTTP_X_MEDIA_WORKER_KEY="wrong").status_code == 401
    settings.COMMUNITY_MEDIA = {**settings.COMMUNITY_MEDIA, "WORKER_SECRET": ""}
    assert client.post(endpoint, {}, format="json", HTTP_X_MEDIA_WORKER_KEY="").status_code == 401


@pytest.mark.django_db
def test_playback_cannot_traverse_or_read_other_videos(make_video, make_user, store):
    user = make_user()
    a, b = make_video(), make_video()
    ticket = playback.ticket(user, a.id)["url"].split("ticket=")[1]
    for path, video_id in [("../../source.mp4", a.id), ("master.m3u8", b.id)]:
        with pytest.raises(DomainError):
            playback.asset_response(video_id, path, ticket, store)
    store.manifest = "#EXTM3U\nhttps://evil.invalid/file\n"
    with pytest.raises(DomainError):
        playback.asset_response(a.id, "master.m3u8", ticket, store)


@pytest.mark.django_db
def test_observation_dedup_and_conflicting_replay(make_video):
    video = make_video()
    event = {"event_id": uuid.uuid4(), "video_id": video.id, "session_id": uuid.uuid4(), "kind": "heartbeat",
             "watched_ms": 1000, "buffering_ms": 10, "occurred_at": timezone.now()}
    assert telemetry.record_events([event])["accepted"] == 1
    assert telemetry.record_events([event])["duplicates"] == 1
    with pytest.raises(DomainError):
        telemetry.record_events([{**event, "watched_ms": 2000}])
    assert PlaybackEvent.objects.count() == 1
    assert OutboxEvent.objects.count() == 1


@pytest.mark.django_db
def test_outbox_acknowledgement_is_fenced_and_recoverable():
    event = OutboxEvent.objects.create(topic=TOPIC_JOBS, key="test", payload={"schema_version": 1})
    first = claim_events()[0]
    assert claim_events() == []
    OutboxEvent.objects.filter(pk=event.id).update(claim_expires_at=timezone.now() - timedelta(seconds=1))
    second = claim_events()[0]
    acknowledge(first, True)
    event.refresh_from_db()
    assert event.delivered_at is None
    acknowledge(second, True)
    event.refresh_from_db()
    assert event.delivered_at is not None


@pytest.mark.django_db
def test_body_limits_and_generation_capabilities(make_user):
    client = APIClient()
    client.force_authenticate(user=make_user())
    response = client.post("/api/v1/media/uploads", '{"title":"' + "x" * 70000 + '"}', content_type="application/json")
    assert response.status_code == 413
    assert not client.get("/api/v1/media/capabilities").data["generation"]["enabled"]
