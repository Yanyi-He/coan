import uuid
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.utils import timezone

from apps.community_media.models import Video, VideoState


@pytest.fixture(autouse=True)
def media_settings(settings):
    settings.COMMUNITY_MEDIA = {**settings.COMMUNITY_MEDIA, "RATE_LIMIT_ENABLED": False, "WORKER_SECRET": "test-only-worker-key"}
    cache.clear()


@pytest.fixture
def make_video(make_user):
    def factory(creator=None, **overrides):
        creator = creator or make_user()
        fields = {"creator": creator, "title": "A community test clip", "category": "community", "language": "en",
                  "source_bytes": 100, "source_key": f"sources/{uuid.uuid4()}/original", "source_etag": '"source-etag"',
                  "state": VideoState.PUBLISHED, "published_at": timezone.now() - timedelta(seconds=2),
                  "output_prefix": f"processed/{uuid.uuid4()}/test/1/", "duration_ms": 10000}
        fields.update(overrides)
        return Video.objects.create(**fields)
    return factory


class FakeStore:
    def __init__(self):
        self.objects = {}
        self.begins = 0
        self.completions = 0
        self.manifest = "#EXTM3U\n360p/index.m3u8\n"

    def begin(self, key, content_type):
        self.begins += 1
        return "fake-multipart-id"

    def head(self, key):
        return self.objects.get(key)

    def complete(self, upload, parts):
        self.completions += 1
        self.objects[upload.video.source_key] = {"ContentLength": upload.video.source_bytes, "ETag": '"complete-etag"'}

    def abort(self, upload):
        return None

    def text(self, key):
        return self.manifest

    def asset_url(self, key):
        return "https://objects.example.invalid/private-object?signature=test"


@pytest.fixture
def store():
    return FakeStore()
