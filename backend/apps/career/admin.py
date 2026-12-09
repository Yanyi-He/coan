from __future__ import annotations

from django.contrib import admin

from .models import ResumeReview, ReviewEvent


class ReviewEventInline(admin.TabularInline):
    model = ReviewEvent
    extra = 0
    can_delete = False
    readonly_fields = ["seq", "type", "payload", "created_at"]


@admin.register(ResumeReview)
class ResumeReviewAdmin(admin.ModelAdmin):
    list_display = ["id", "user", "status", "job_title", "is_sample", "error_code", "created_at"]
    list_filter = ["status", "is_sample", "error_code"]
    search_fields = ["id", "user__username", "job_title"]
    date_hierarchy = "created_at"
    readonly_fields = [f.name for f in ResumeReview._meta.fields]
    exclude = ["resume_file"]
    inlines = [ReviewEventInline]

    def has_add_permission(self, request) -> bool:  # type: ignore[no-untyped-def]
        return False
