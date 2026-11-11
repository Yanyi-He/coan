from django.contrib import admin
from django.db.models import QuerySet
from django.http import HttpRequest

from .models import VolunteerApplication


@admin.register(VolunteerApplication)
class VolunteerApplicationAdmin(admin.ModelAdmin):
    list_display = ["name", "email", "role_list", "languages", "availability", "status", "created_at"]
    list_filter = ["status", "languages", "availability", "created_at"]
    search_fields = ["name", "email", "message", "city"]
    readonly_fields = ["user", "created_at", "updated_at", "lang"]
    actions = ["mark_contacted", "mark_onboarded"]
    date_hierarchy = "created_at"

    @admin.display(description="Roles")
    def role_list(self, obj: VolunteerApplication) -> str:
        return ", ".join(obj.roles)

    @admin.action(description="Mark as contacted")
    def mark_contacted(self, request: HttpRequest, queryset: QuerySet[VolunteerApplication]) -> None:
        queryset.filter(status=VolunteerApplication.Status.NEW).update(status=VolunteerApplication.Status.CONTACTED)

    @admin.action(description="Mark as onboarded")
    def mark_onboarded(self, request: HttpRequest, queryset: QuerySet[VolunteerApplication]) -> None:
        queryset.update(status=VolunteerApplication.Status.ONBOARDED)
