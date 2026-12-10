from django.contrib import admin

from apps.core.admin import TranslatableAdmin

from .models import Comment, Community, Post, Report


@admin.register(Community)
class CommunityAdmin(admin.ModelAdmin):
    list_display = ("slug", "sort_order", "is_archived")
    filter_horizontal = ("moderators",)


@admin.register(Post)
class PostAdmin(TranslatableAdmin):
    list_display = ("title", "community", "author", "status", "score", "comment_count", "is_pinned", "created_at")
    list_filter = ("status", "community", "is_pinned", "is_locked")
    search_fields = ("title", "body", "author__username")
    raw_id_fields = ("author", "accepted_comment")


@admin.register(Comment)
class CommentAdmin(TranslatableAdmin):
    list_display = ("id", "post", "author", "status", "score", "created_at")
    list_filter = ("status",)
    raw_id_fields = ("post", "author", "parent")


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("id", "reason", "status", "reporter", "post", "comment", "created_at")
    list_filter = ("status", "reason")
    raw_id_fields = ("reporter", "post", "comment", "resolved_by")
