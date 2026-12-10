from __future__ import annotations

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.request import Request
from rest_framework.response import Response

from apps.core.exceptions import DomainError
from apps.core.i18n import get_request_lang
from apps.core.permissions import IsModerator, is_moderator

from . import selectors, services
from . import serializers as s
from .models import Comment, Community, ContentStatus, Post, Report


class CommunityListView(ListAPIView):
    serializer_class = s.CommunitySerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = None

    def get_queryset(self):  # type: ignore[override]
        return Community.objects.filter(is_archived=False).annotate(
            post_count=Count("posts", filter=Q(posts__status=ContentStatus.PUBLISHED))
        )


class CommunityDetailView(RetrieveAPIView):
    serializer_class = s.CommunitySerializer
    permission_classes = [permissions.AllowAny]
    lookup_field = "slug"
    queryset = Community.objects.annotate(post_count=Count("posts", filter=Q(posts__status=ContentStatus.PUBLISHED)))


class PostViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Reddit-style feed. `sort`: hot | new | top | active | relevance; `t`: day | week | month | year | all."""

    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    http_method_names = ["get", "post", "patch", "delete"]

    def get_throttles(self):  # type: ignore[no-untyped-def]
        self.throttle_scope = "write" if self.request.method != "GET" else ""
        return super().get_throttles()

    def get_queryset(self):  # type: ignore[override]
        params = self.request.GET
        return selectors.post_feed(
            user=self.request.user,
            community=params.get("community"),
            sort=params.get("sort", "hot"),
            window=params.get("t", "week"),
            q=params.get("q"),
            author=params.get("author"),
            saved=params.get("saved") == "1",
            flair=params.get("flair"),
            lang=get_request_lang(self.request),
        )

    def get_serializer_class(self):  # type: ignore[no-untyped-def]
        if self.action == "retrieve":
            return s.PostDetailSerializer
        return s.PostListSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter("community", str),
            OpenApiParameter("sort", str),
            OpenApiParameter("t", str),
            OpenApiParameter("q", str),
            OpenApiParameter("author", str),
            OpenApiParameter("saved", str),
        ]
    )
    def list(self, request: Request, *args, **kwargs) -> Response:  # type: ignore[no-untyped-def]
        return super().list(request, *args, **kwargs)

    def retrieve(self, request: Request, *args, **kwargs) -> Response:  # type: ignore[no-untyped-def]
        published = Post.objects.filter(pk=kwargs["pk"], status=ContentStatus.PUBLISHED)
        post = (
            selectors.with_viewer_state(published, request.user)
            .select_related("author", "author__point_account", "community")
            .first()
        )
        if post is None:
            return super().retrieve(request, *args, **kwargs)  # the usual 404
        lang = get_request_lang(request)
        own = request.user.is_authenticated and post.author_id == request.user.pk
        if not (own or is_moderator(request.user) or post.is_available_in(lang)):
            raise DomainError(
                "This post isn't available in this language yet.",
                code="not_in_language",
                status_code=404,
                extra={"languages": post.langs},
            )
        return Response(s.PostDetailSerializer(post, context={"request": request}).data)

    @extend_schema(request=s.PostWriteSerializer, responses={201: s.PostDetailSerializer})
    def create(self, request: Request, *args, **kwargs) -> Response:  # type: ignore[no-untyped-def]
        ser = s.PostWriteSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        post = services.create_post(request.user, **ser.validated_data)
        post = (
            selectors.with_viewer_state(Post.objects.filter(pk=post.pk), request.user)
            .select_related("author", "community")
            .get()
        )
        return Response(s.PostDetailSerializer(post, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=s.PostEditSerializer, responses=s.PostDetailSerializer)
    def partial_update(self, request: Request, *args, **kwargs) -> Response:  # type: ignore[no-untyped-def]
        post = self.get_object()
        ser = s.PostEditSerializer(data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        services.edit_post(post, request.user, **ser.validated_data)
        return self.retrieve(request, *args, **kwargs)

    def destroy(self, request: Request, *args, **kwargs) -> Response:  # type: ignore[no-untyped-def]
        services.delete_own_post(self.get_object(), request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=s.VoteSerializer)
    @action(detail=True, methods=["post"], permission_classes=[permissions.IsAuthenticated])
    def vote(self, request: Request, pk: str) -> Response:
        ser = s.VoteSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        post = get_object_or_404(Post, pk=pk, status=ContentStatus.PUBLISHED)
        return Response(services.vote(request.user, post=post, value=ser.validated_data["value"]))

    @action(detail=True, methods=["post"], permission_classes=[permissions.IsAuthenticated])
    def bookmark(self, request: Request, pk: str) -> Response:
        post = get_object_or_404(Post, pk=pk, status=ContentStatus.PUBLISHED)
        return Response({"saved": services.toggle_save(request.user, post)})

    @action(detail=True, methods=["get"], permission_classes=[permissions.AllowAny])
    def comments(self, request: Request, pk: str) -> Response:
        post = get_object_or_404(Post, pk=pk)
        tree = selectors.comment_tree(post, user=request.user, sort=request.GET.get("sort", "best"))
        node = s.CommentNodeSerializer(context={"request": request})
        return Response({"results": [node.to_representation(n) for n in tree]})

    @action(detail=True, methods=["post"], permission_classes=[permissions.IsAuthenticated])
    def accept(self, request: Request, pk: str) -> Response:
        post = get_object_or_404(Post, pk=pk)
        comment = get_object_or_404(Comment, pk=request.data.get("comment"))
        services.accept_answer(request.user, post, comment)
        return Response({"accepted_comment_id": comment.pk})

    @action(detail=True, methods=["post"], permission_classes=[IsModerator])
    def moderate(self, request: Request, pk: str) -> Response:
        post = get_object_or_404(Post, pk=pk)
        op = request.data.get("op")
        if op == "remove":
            services.moderate_remove(request.user, post=post, violation=bool(request.data.get("violation", True)))
        elif op in {"pin", "unpin"}:
            services.set_flags(request.user, post, pinned=op == "pin")
        elif op in {"lock", "unlock"}:
            services.set_flags(request.user, post, locked=op == "lock")
        else:
            return Response({"error": {"code": "invalid_op", "message": "Unknown operation."}}, status=400)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CommentViewSet(
    mixins.CreateModelMixin, mixins.UpdateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet
):
    queryset = Comment.objects.select_related("author", "post")
    serializer_class = s.CommentSerializer
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["post", "patch", "delete"]
    throttle_scope = "write"

    @extend_schema(request=s.CommentWriteSerializer, responses={201: s.CommentSerializer})
    def create(self, request: Request, *args, **kwargs) -> Response:  # type: ignore[no-untyped-def]
        ser = s.CommentWriteSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        comment = services.create_comment(request.user, **ser.validated_data)
        return Response(s.CommentSerializer(comment).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request: Request, *args, **kwargs) -> Response:  # type: ignore[no-untyped-def]
        comment = services.edit_comment(self.get_object(), request.user, body=str(request.data.get("body", "")))
        return Response(s.CommentSerializer(comment).data)

    def destroy(self, request: Request, *args, **kwargs) -> Response:  # type: ignore[no-untyped-def]
        services.delete_own_comment(self.get_object(), request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=s.VoteSerializer)
    @action(detail=True, methods=["post"])
    def vote(self, request: Request, pk: str) -> Response:
        ser = s.VoteSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        comment = get_object_or_404(Comment, pk=pk, status=ContentStatus.PUBLISHED)
        return Response(services.vote(request.user, comment=comment, value=ser.validated_data["value"]))

    @action(detail=True, methods=["post"], permission_classes=[IsModerator])
    def remove(self, request: Request, pk: str) -> Response:
        services.moderate_remove(
            request.user, comment=self.get_object(), violation=bool(request.data.get("violation", True))
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReportViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = s.ReportSerializer

    def get_permissions(self):  # type: ignore[no-untyped-def]
        if self.action in {"list", "resolve"}:
            return [IsModerator()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):  # type: ignore[override]
        status_filter = self.request.GET.get("status", Report.Status.OPEN)
        return Report.objects.filter(status=status_filter).select_related(
            "reporter", "post", "comment", "comment__post"
        )

    @extend_schema(request=s.ReportWriteSerializer, responses={201: s.ReportSerializer})
    def create(self, request: Request, *args, **kwargs) -> Response:  # type: ignore[no-untyped-def]
        ser = s.ReportWriteSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        report = services.report(request.user, **ser.validated_data)
        return Response({"id": report.pk}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def resolve(self, request: Request, pk: str) -> Response:
        report = get_object_or_404(Report, pk=pk)
        services.resolve_report(request.user, report, action=request.data.get("action", "dismiss"))
        return Response(status=status.HTTP_204_NO_CONTENT)
