from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.core.exceptions import Conflict, DomainError

from .events import TOPIC_PLAYBACK, emit
from .models import PlaybackEvent, Video, VideoState
from .uploads import fingerprint


@transaction.atomic
def record_events(events):
    now = timezone.now()
    public_ids = set(
        Video.objects.filter(pk__in=[e["video_id"] for e in events], state=VideoState.PUBLISHED).values_list(
            "id", flat=True
        )
    )
    accepted = 0
    for data in events:
        if data["video_id"] not in public_ids:
            raise DomainError("One of these videos is unavailable.", status_code=404, code="not_found")
        if not now - timedelta(hours=24) <= data["occurred_at"] <= now + timedelta(minutes=5):
            raise DomainError("Event timestamp is outside the acceptance window.", code="invalid_event_time")
        payload = {
            k: (v.isoformat() if hasattr(v, "isoformat") else str(v) if k.endswith("_id") else v)
            for k, v in data.items()
        }
        digest = fingerprint(payload)
        event, created = PlaybackEvent.objects.get_or_create(
            id=data["event_id"],
            defaults={
                "video_id": data["video_id"],
                "session_id": data["session_id"],
                "kind": data["kind"],
                "watched_ms": data["watched_ms"],
                "buffering_ms": data["buffering_ms"],
                "occurred_at": data["occurred_at"],
                "fingerprint": digest,
            },
        )
        if event.fingerprint != digest:
            raise Conflict("Event ID was reused with a different body.", code="event_id_conflict")
        if created:
            # Preserve the client observation ID separately from the outbox envelope ID.
            emit(TOPIC_PLAYBACK, data["video_id"], "playback.observed", {"observation": payload})
            accepted += 1
    return {"accepted": accepted, "duplicates": len(events) - accepted}
