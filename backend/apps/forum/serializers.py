from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.core.serializers import I18nTextField, UserSummarySerializer
from apps.core.text import excerpt

from .models import Comment, Community, ContentStatus, Post, Report


class CommunitySerializer(serializers.ModelSerializer):
    name = I18nTextField()
    description = I18nTextField()
    rules = I18nTextField()
    post_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Community
        fields = ["slug", "name", "description", "rules", "color", "post_count"]


class CommunityRefSerializer(serializers.ModelSerializer):
    name = I18nTextField()

    class Meta:
        model = Community
        fields = ["slug", "name", "color"]


class PostListSerializer(serializers.ModelSerializer):
    author = UserSummarySerializer(read_only=True)
    community = CommunityRefSerializer(read_only=True)
    excerpt = serializers.SerializerMethodField()
    my_vote = serializers.IntegerField(read_only=True, default=0)
    is_saved = serializers.BooleanField(read_only=True, default=False)
    is_solved = serializers.SerializerMethodField()

    class Meta:
        model = Post
        fields = [
            "id",
            "community",
            "author",
            "kind",
            "title",
            "excerpt",
            "url",
            "flair",
            "language",
            "score",
            "comment_count",
            "is_pinned",
            "is_locked",
            "is_solved",
            "my_vote",
            "is_saved",
            "created_at",
            "edited_at",
        ]

    def get_excerpt(self, obj: Post) -> str:
        return excerpt(obj.body, 220)

    def get_is_solved(self, obj: Post) -> bool:
        return obj.accepted_comment_id is not None


class PostDetailSerializer(PostListSerializer):
    accepted_comment_id = serializers.IntegerField(read_only=True)

    class Meta(PostListSerializer.Meta):
        fields = [*PostListSerializer.Meta.fields, "body", "upvotes", "downvotes", "accepted_comment_id"]


class PostWriteSerializer(serializers.Serializer):
    community = serializers.SlugRelatedField(slug_field="slug", queryset=Community.objects.filter(is_archived=False))
    kind = serializers.ChoiceField(choices=Post.Kind.choices, default=Post.Kind.TEXT)
    title = serializers.CharField(min_length=4, max_length=200)
    body = serializers.CharField(max_length=40_000, required=False, allow_blank=True, default="")
    url = serializers.URLField(required=False, allow_blank=True, default="")
    flair = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")


class PostEditSerializer(serializers.Serializer):
    title = serializers.CharField(min_length=4, max_length=200, required=False)
    body = serializers.CharField(max_length=40_000, required=False, allow_blank=True)
    flair = serializers.CharField(max_length=32, required=False, allow_blank=True)


class CommentNodeSerializer(serializers.Serializer):
    """Serializes the dict tree produced by selectors.comment_tree."""

    def to_representation(self, node: dict[str, Any]) -> dict[str, Any]:
        c: Comment = node["obj"]
        visible = c.status == ContentStatus.PUBLISHED
        return {
            "id": c.pk,
            "parent_id": c.parent_id,
            "depth": c.depth,
            "author": UserSummarySerializer(c.author).data if visible else None,
            "body": c.body if visible else "",
            "status": c.status,
            "language": c.language,
            "score": c.score,
            "my_vote": node["my_vote"],
            "created_at": c.created_at,
            "edited_at": c.edited_at,
            "children": [self.to_representation(child) for child in node["children"]],
        }


class CommentWriteSerializer(serializers.Serializer):
    post = serializers.PrimaryKeyRelatedField(queryset=Post.objects.all())
    parent = serializers.PrimaryKeyRelatedField(queryset=Comment.objects.all(), required=False, allow_null=True)
    body = serializers.CharField(min_length=1, max_length=10_000)


class CommentSerializer(serializers.ModelSerializer):
    author = UserSummarySerializer(read_only=True)

    class Meta:
        model = Comment
        fields = ["id", "post", "parent", "depth", "author", "body", "language", "score", "created_at", "edited_at"]


class VoteSerializer(serializers.Serializer):
    value = serializers.ChoiceField(choices=[-1, 0, 1])


class ReportWriteSerializer(serializers.Serializer):
    post = serializers.PrimaryKeyRelatedField(queryset=Post.objects.all(), required=False, allow_null=True)
    comment = serializers.PrimaryKeyRelatedField(queryset=Comment.objects.all(), required=False, allow_null=True)
    reason = serializers.ChoiceField(choices=Report.Reason.choices)
    detail = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if bool(attrs.get("post")) == bool(attrs.get("comment")):
            raise serializers.ValidationError("Report either a post or a comment.")
        return attrs


class ReportSerializer(serializers.ModelSerializer):
    reporter = UserSummarySerializer(read_only=True)
    target_title = serializers.SerializerMethodField()
    target_excerpt = serializers.SerializerMethodField()

    class Meta:
        model = Report
        fields = [
            "id",
            "reporter",
            "post",
            "comment",
            "reason",
            "detail",
            "status",
            "target_title",
            "target_excerpt",
            "created_at",
        ]

    def get_target_title(self, obj: Report) -> str:
        return obj.post.title if obj.post_id else obj.comment.post.title

    def get_target_excerpt(self, obj: Report) -> str:
        return excerpt(obj.post.body if obj.post_id else obj.comment.body, 200)
