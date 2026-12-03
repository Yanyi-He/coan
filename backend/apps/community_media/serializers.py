import json
import re

from rest_framework import serializers

from apps.core.serializers import UserSummarySerializer

from .config import option
from .models import Video, VideoComment


class VideoSerializer(serializers.ModelSerializer):
    creator = UserSummarySerializer(read_only=True)
    like_count = serializers.IntegerField(read_only=True, default=0)
    comment_count = serializers.IntegerField(read_only=True, default=0)
    viewer_liked = serializers.BooleanField(read_only=True, default=False)
    viewer_following = serializers.BooleanField(read_only=True, default=False)
    poster_url = serializers.SerializerMethodField()

    class Meta:
        model = Video
        fields = [
            "id",
            "title",
            "description",
            "category",
            "language",
            "creator",
            "state",
            "duration_ms",
            "width",
            "height",
            "published_at",
            "like_count",
            "comment_count",
            "viewer_liked",
            "viewer_following",
            "poster_url",
        ]

    def get_poster_url(self, video):
        return f"/api/bff/media/playback/{video.id}/poster.jpg" if video.state == "published" else None


class CreatorVideoSerializer(VideoSerializer):
    job = serializers.SerializerMethodField()

    class Meta(VideoSerializer.Meta):
        fields = [*VideoSerializer.Meta.fields, "created_at", "source_bytes", "review_note", "quality", "job"]

    def get_job(self, video):
        job = next(iter(video.jobs.all()), None)
        return {"state": job.state, "attempts": job.attempts, "error_code": job.error_code} if job else None


class UploadStartSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=160)
    description = serializers.CharField(max_length=2000, allow_blank=True, default="")
    category = serializers.ChoiceField(choices=Video.Category.choices)
    language = serializers.ChoiceField(choices=["en", "zh", "bilingual"])
    content_type = serializers.ChoiceField(choices=["video/mp4", "video/quicktime", "video/webm"])
    source_bytes = serializers.IntegerField(min_value=1)
    rights_confirmed = serializers.BooleanField()

    def validate_source_bytes(self, value):
        if value > option("MAX_SOURCE_BYTES"):
            raise serializers.ValidationError("The source video is too large.")
        return value

    def validate_rights_confirmed(self, value):
        if not value:
            raise serializers.ValidationError("Confirm permission to share this video.")
        return value


class PartSerializer(serializers.Serializer):
    number = serializers.IntegerField(min_value=1, max_value=10000)
    etag = serializers.RegexField(r'^"?[a-zA-Z0-9-]{1,100}"?$', max_length=102)


class CompleteSerializer(serializers.Serializer):
    parts = PartSerializer(many=True, allow_empty=False, max_length=100)


class PartNumbersSerializer(serializers.Serializer):
    numbers = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=10000), min_length=1, max_length=32
    )


class CommentSerializer(serializers.ModelSerializer):
    author = UserSummarySerializer(read_only=True)

    class Meta:
        model = VideoComment
        fields = ["id", "body", "author", "created_at"]


class LeaseSerializer(serializers.Serializer):
    lease_version = serializers.IntegerField(min_value=1)


class ResultSerializer(LeaseSerializer):
    output_prefix = serializers.RegexField(r"^processed/[a-f0-9-]{36}/[a-f0-9-]{36}/[1-9][0-9]*/$")
    duration_ms = serializers.IntegerField(min_value=1, max_value=180000)
    width = serializers.IntegerField(min_value=16, max_value=4096)
    height = serializers.IntegerField(min_value=16, max_value=4096)
    renditions = serializers.ListField(child=serializers.DictField(), min_length=1, max_length=3)
    quality = serializers.JSONField()

    def validate_renditions(self, value):
        for rendition in value:
            if not re.fullmatch(r"[1-9][0-9]{1,3}p", str(rendition.get("name", ""))) or any(
                not isinstance(rendition.get(k), int) or not 1 <= rendition[k] <= 100_000_000
                for k in ["width", "height", "bandwidth"]
            ):
                raise serializers.ValidationError("Invalid rendition metadata.")
        return value

    def validate_quality(self, value):
        if not isinstance(value, dict) or len(json.dumps(value)) > 8192:
            raise serializers.ValidationError("Quality metadata is too large.")
        if not re.fullmatch(r"[a-f0-9]{64}", value.get("source_sha256", "")):
            raise serializers.ValidationError("Source digest is required.")
        return value


class PlaybackEventSerializer(serializers.Serializer):
    event_id = serializers.UUIDField()
    video_id = serializers.UUIDField()
    session_id = serializers.UUIDField()
    kind = serializers.ChoiceField(choices=["play", "pause", "complete", "error", "heartbeat"])
    watched_ms = serializers.IntegerField(min_value=0, max_value=180000)
    buffering_ms = serializers.IntegerField(min_value=0, max_value=180000)
    occurred_at = serializers.DateTimeField()
