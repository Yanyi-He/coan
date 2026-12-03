import json
import re

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, serializers, status
from rest_framework.exceptions import NotAuthenticated, ParseError
from rest_framework.parsers import BaseParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import DomainError
from apps.core.pagination import CreatedCursorPagination
from apps.core.permissions import IsModerator

from . import interactions, jobs, playback, selectors, telemetry, uploads
from . import serializers as s
from .config import option
from .models import Video, VideoComment, VideoState
from .security import IsMediaWorker, WorkerAuthentication, enforce_limit
from .storage import ObjectStore


class BoundedJSONParser(BaseParser):
    media_type = "application/json"

    def parse(self, stream, media_type=None, parser_context=None):
        data = stream.read(65537)
        if len(data) > 65536:
            raise DomainError("Request is too large.", code="request_too_large", status_code=413)
        try:
            return json.loads(data)
        except (ValueError, UnicodeDecodeError, RecursionError) as exc:
            raise ParseError("Invalid JSON.") from exc


class MediaView(APIView):
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    parser_classes = [BoundedJSONParser]
    throttle_classes = []  # Expensive media writes use atomic shared limits below, not DRF's approximate limiter.

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            enforce_limit(request, "write", 120)


def validated(cls, request):
    serializer = cls(data=request.data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def idempotency_key(request):
    key = request.headers.get("Idempotency-Key", "")
    if not re.fullmatch(r"[a-zA-Z0-9:_-]{8,80}", key):
        raise DomainError(
            "An Idempotency-Key of 8–80 letters, numbers, colons, underscores or hyphens is required.",
            code="idempotency_key_required",
        )
    return key


class FeedView(MediaView):
    def get(self, request):
        mode = request.query_params.get("mode", "latest")
        category = request.query_params.get("category", "")
        if mode not in {"latest", "following"} or (category and category not in Video.Category.values):
            raise DomainError("Invalid feed filter.", code="invalid_filter")
        if mode == "following" and not request.user.is_authenticated:
            raise NotAuthenticated()
        try:
            size = max(1, min(24, int(request.query_params.get("page_size", 8))))
        except ValueError as exc:
            raise DomainError("Invalid page size.", code="invalid_filter") from exc
        rows, cursor = selectors.feed(
            request.user, mode=mode, category=category, page_size=size, cursor=request.query_params.get("cursor", "")
        )
        return Response({"results": s.VideoSerializer(rows, many=True).data, "next_cursor": cursor})


class VideoDetailView(MediaView):
    def get(self, request, video_id):
        video = get_object_or_404(
            selectors.with_viewer(Video.objects.filter(state=VideoState.PUBLISHED), request.user), pk=video_id
        )
        return Response(s.VideoSerializer(video).data)


class UploadStartView(MediaView):
    @extend_schema(request=s.UploadStartSerializer)
    def post(self, request):
        enforce_limit(request, "upload", 15)
        metadata = validated(s.UploadStartSerializer, request)
        metadata.pop("rights_confirmed")
        upload = uploads.start_upload(request.user, idempotency_key(request), metadata)
        return Response(uploads.upload_description(upload), status=status.HTTP_201_CREATED)


class UploadView(MediaView):
    def get(self, request, video_id):
        if not request.user.is_authenticated:
            raise NotAuthenticated()
        upload = uploads.owned_upload(request.user, video_id, writable=False)
        data = uploads.upload_description(upload)
        data["parts"] = (
            ObjectStore().parts(upload)
            if upload.upload_id and not upload.completed_at and not upload.aborted_at
            else []
        )
        return Response(data)

    def delete(self, request, video_id):
        uploads.abort_upload(request.user, video_id)
        return Response(status=204)


class UploadPartsView(MediaView):
    @extend_schema(request=s.PartNumbersSerializer)
    def post(self, request, video_id):
        return Response(
            {
                "parts": uploads.sign_parts(
                    request.user, video_id, validated(s.PartNumbersSerializer, request)["numbers"]
                )
            }
        )


class UploadCompleteView(MediaView):
    @extend_schema(request=s.CompleteSerializer)
    def post(self, request, video_id):
        video = uploads.complete_upload(request.user, video_id, validated(s.CompleteSerializer, request)["parts"])
        return Response({"id": str(video.id), "state": video.state})


class MineView(MediaView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        query = (
            Video.objects.filter(creator=request.user)
            .select_related("creator")
            .prefetch_related("jobs")
            .order_by("-created_at")
        )
        paginator = CreatedCursorPagination()
        rows = paginator.paginate_queryset(query, request)
        return paginator.get_paginated_response(s.CreatorVideoSerializer(rows, many=True).data)


class LikeView(MediaView):
    def put(self, request, video_id):
        interactions.set_like(request.user, video_id, True)
        return Response({"liked": True})

    def delete(self, request, video_id):
        interactions.set_like(request.user, video_id, False)
        return Response({"liked": False})


class FollowView(MediaView):
    def put(self, request, creator_id):
        interactions.set_follow(request.user, creator_id, True)
        return Response({"following": True})

    def delete(self, request, creator_id):
        interactions.set_follow(request.user, creator_id, False)
        return Response({"following": False})


class CommentInput(serializers.Serializer):
    body = serializers.CharField(max_length=1200)


class CommentsView(MediaView):
    def get(self, request, video_id):
        interactions.public_video(video_id)
        query = VideoComment.objects.filter(video_id=video_id, removed_at__isnull=True).select_related("author")
        paginator = CreatedCursorPagination()
        paginator.ordering = "created_at"
        return paginator.get_paginated_response(
            s.CommentSerializer(paginator.paginate_queryset(query, request), many=True).data
        )

    @extend_schema(request=CommentInput)
    def post(self, request, video_id):
        enforce_limit(request, "comment", 20)
        comment = interactions.add_comment(
            request.user, video_id, idempotency_key(request), validated(CommentInput, request)["body"]
        )
        return Response(s.CommentSerializer(comment).data, status=201)


class CommentDeleteView(MediaView):
    def delete(self, request, comment_id):
        interactions.remove_comment(request.user, comment_id)
        return Response(status=204)


class ReportInput(serializers.Serializer):
    reason = serializers.CharField(max_length=500)


class ReportView(MediaView):
    @extend_schema(request=ReportInput)
    def post(self, request, video_id):
        interactions.report_video(request.user, video_id, validated(ReportInput, request)["reason"])
        return Response({"received": True}, status=202)


class TransitionInput(serializers.Serializer):
    action = serializers.ChoiceField(choices=["submit", "withdraw", "approve", "reject", "remove"])
    note = serializers.CharField(max_length=500, allow_blank=True, default="")


class TransitionView(MediaView):
    @extend_schema(request=TransitionInput)
    def post(self, request, video_id):
        body = validated(TransitionInput, request)
        video = interactions.transition_video(request.user, video_id, **body)
        return Response({"id": str(video.id), "state": video.state})


class ReviewQueueView(MineView):
    permission_classes = [IsModerator]

    def get(self, request):
        query = Video.objects.filter(state=VideoState.PENDING_REVIEW).select_related("creator").prefetch_related("jobs")
        paginator = CreatedCursorPagination()
        return paginator.get_paginated_response(
            s.CreatorVideoSerializer(paginator.paginate_queryset(query, request), many=True).data
        )


class PlaybackTicketView(MediaView):
    def get(self, request, video_id):
        return Response(playback.ticket(request.user, video_id))


class PlaybackAssetView(MediaView):
    def get(self, request, video_id, asset):
        return playback.asset_response(video_id, asset, request.query_params.get("ticket", ""))


class TelemetryInput(serializers.Serializer):
    events = s.PlaybackEventSerializer(many=True, max_length=25, allow_empty=False)


class TelemetryView(MediaView):
    permission_classes = [permissions.AllowAny]

    @extend_schema(request=TelemetryInput)
    def post(self, request):
        data = validated(TelemetryInput, request)
        enforce_limit(request, "observations", 600, cost=len(data["events"]))
        return Response(telemetry.record_events(data["events"]), status=202)


class CapabilitiesView(MediaView):
    def get(self, request):
        return Response(
            {
                "schema_version": 1,
                "generation": {"enabled": False, "contract": "coan.media.generation.v1"},
                "uploads": {"max_bytes": option("MAX_SOURCE_BYTES"), "part_bytes": option("PART_SIZE")},
                "live": False,
            }
        )


class GenerationView(MediaView):
    def post(self, request):
        # A reserved extension point is deliberately not an accepted/enqueued job.
        raise DomainError(
            "Video generation is not enabled in this release.", code="generation_not_enabled", status_code=501
        )


class WorkerView(MediaView):
    authentication_classes = [WorkerAuthentication]
    permission_classes = [IsMediaWorker]

    def initial(self, request, *args, **kwargs):
        # Service auth has no member identity. It is isolated from user rate-limit buckets.
        APIView.initial(self, request, *args, **kwargs)


class JobClaimView(WorkerView):
    def post(self, request, job_id):
        return Response(jobs.claim_job(job_id))


class JobHeartbeatView(WorkerView):
    def post(self, request, job_id):
        jobs.heartbeat(job_id, validated(s.LeaseSerializer, request)["lease_version"])
        return Response({"renewed": True})


class JobFinishView(WorkerView):
    @extend_schema(request=s.ResultSerializer)
    def post(self, request, job_id):
        body = validated(s.ResultSerializer, request)
        version = body.pop("lease_version")
        jobs.finish_job(job_id, version, body)
        return Response({"completed": True})


class FailureInput(s.LeaseSerializer):
    error_code = serializers.RegexField(r"^[a-z0-9_]{1,80}$")


class JobFailView(WorkerView):
    def post(self, request, job_id):
        body = validated(FailureInput, request)
        jobs.fail_job(job_id, body["lease_version"], body["error_code"])
        return Response({"recorded": True})
