from __future__ import annotations

from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest
from django.template.response import TemplateResponse
from django.urls import URLPattern, path

from . import usage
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
    change_list_template = "admin/career/resumereview/change_list.html"

    def has_add_permission(self, request) -> bool:  # type: ignore[no-untyped-def]
        return False

    def get_urls(self) -> list[URLPattern]:
        view = self.admin_site.admin_view(self.usage_view)
        return [path("usage/", view, name="career_resumereview_usage"), *super().get_urls()]

    def usage_view(self, request: HttpRequest) -> TemplateResponse:
        """Read only: counts and averages, no résumé text and no names."""
        if not self.has_view_permission(request):
            raise PermissionDenied
        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Résumé reviews: usage and quality",
            "report": usage.report(),
        }
        return TemplateResponse(request, "admin/career/resumereview/usage.html", context)


@admin.register(ReviewOutcome)
class ReviewOutcomeAdmin(admin.ModelAdmin):
    list_display = ["id", "month", "reward", "rating"]
    date_hierarchy = "month"
    readonly_fields = [f.name for f in ReviewOutcome._meta.fields]

    def has_add_permission(self, request) -> bool:  # type: ignore[no-untyped-def]
        return False
