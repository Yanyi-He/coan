from __future__ import annotations

import os

from django.contrib import admin
from django.db.models import QuerySet
from django.http import FileResponse, Http404, HttpRequest
from django.shortcuts import get_object_or_404
from django.urls import URLPattern, path, reverse
from django.utils.html import format_html

from .models import VolunteerApplication


@admin.register(VolunteerApplication)
class VolunteerApplicationAdmin(admin.ModelAdmin):
    list_display = ["name", "email", "role_list", "resume_flag", "languages", "availability", "status", "created_at"]
    list_filter = ["status", "languages", "availability", "created_at"]
    search_fields = ["name", "email", "city", "resume_text"]
    # The file itself is never edited here; it is downloaded through resume_view below.
    exclude = ["resume", "resume_name"]
    readonly_fields = ["user", "created_at", "updated_at", "lang", "resume_download", "resume_text"]
    actions = ["mark_contacted", "mark_onboarded"]
    date_hierarchy = "created_at"

    @admin.display(description="Roles")
    def role_list(self, obj: VolunteerApplication) -> str:
        return ", ".join(obj.roles)

    @admin.display(description="Résumé", boolean=True)
    def resume_flag(self, obj: VolunteerApplication) -> bool:
        return obj.has_resume

    @admin.display(description="Résumé file")
    def resume_download(self, obj: VolunteerApplication) -> str:
        if not obj.pk or not obj.resume:
            return "—"
        url = reverse("admin:volunteers_volunteerapplication_resume", args=[obj.pk])
        return format_html('<a href="{}">Download {}</a>', url, obj.resume_name or "résumé")

    def get_urls(self) -> list[URLPattern]:
        extra = [
            path(
                "<int:pk>/resume/",
                self.admin_site.admin_view(self.resume_view),
                name="volunteers_volunteerapplication_resume",
            )
        ]
        return extra + super().get_urls()

    def resume_view(self, request: HttpRequest, pk: int) -> FileResponse:
        obj = get_object_or_404(VolunteerApplication, pk=pk)
        if not self.has_view_permission(request, obj) or not obj.resume:
            raise Http404
        ext = os.path.splitext(obj.resume.name)[1]
        filename = obj.resume_name or f"resume-{obj.pk}{ext}"
        response = FileResponse(obj.resume.open("rb"), as_attachment=True, filename=filename)
        response["X-Content-Type-Options"] = "nosniff"
        return response  # admin_view already marks it never-cache

    @admin.action(description="Mark as contacted")
    def mark_contacted(self, request: HttpRequest, queryset: QuerySet[VolunteerApplication]) -> None:
        queryset.filter(status=VolunteerApplication.Status.NEW).update(status=VolunteerApplication.Status.CONTACTED)

    @admin.action(description="Mark as onboarded")
    def mark_onboarded(self, request: HttpRequest, queryset: QuerySet[VolunteerApplication]) -> None:
        queryset.update(status=VolunteerApplication.Status.ONBOARDED)
