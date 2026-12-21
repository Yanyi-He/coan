from __future__ import annotations

from django.contrib import admin

from .models import ResumeReview, ReviewEvent, ReviewOutcome


class ReviewEventInline(admin.TabularInline):
    model = ReviewEvent
    extra = 0
    can_delete = False
    readonly_fields = ["seq", "type", "payload", "created_at"]


@admin.register(ResumeReview)
class ResumeReviewAdmin(admin.ModelAdmin):
    list_display = ["id", "user", "phase", "status", "job_title", "rating", "is_sample", "error_code", "created_at"]
    list_filter = ["status", "phase", "is_sample", "rating", "error_code"]
    search_fields = ["id", "user__username", "job_title"]
    date_hierarchy = "created_at"
    readonly_fields = [f.name for f in ResumeReview._meta.fields if f.name != "contacts"]
    exclude = ["resume_file", "contacts"]  # contact details stay out of the admin
    inlines = [ReviewEventInline]

    def has_add_permission(self, request) -> bool:  # type: ignore[no-untyped-def]
        return False


@admin.register(ReviewOutcome)
class ReviewOutcomeAdmin(admin.ModelAdmin):
    list_display = ["id", "month", "reward", "rating"]
    date_hierarchy = "month"
    readonly_fields = [f.name for f in ReviewOutcome._meta.fields]

    def has_add_permission(self, request) -> bool:  # type: ignore[no-untyped-def]
        return False
