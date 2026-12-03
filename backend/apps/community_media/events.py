"""A database event and its domain mutation always share one transaction."""

from .models import OutboxEvent

TOPIC_JOBS = "coan.media.jobs.v1"
TOPIC_LIFECYCLE = "coan.media.lifecycle.v1"
TOPIC_PLAYBACK = "coan.media.playback.v1"
TOPIC_DEAD_LETTERS = "coan.media.deadletter.v1"


def emit(topic, key, event_type, data, *, available_at=None):
    event = OutboxEvent(topic=topic, key=str(key))
    event.payload = {"schema_version": 1, "event_id": str(event.id), "event_type": event_type, **data}
    if available_at is not None:
        event.available_at = available_at
    event.save()
    return event


def enqueue(job):
    return emit(
        TOPIC_JOBS,
        job.video_id,
        "video.processing.requested",
        {
            "job_id": str(job.id),
            "video_id": str(job.video_id),
            "generation": job.generation,
        },
        available_at=job.available_at,
    )
