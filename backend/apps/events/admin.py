from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest

from apps.core.admin import BilingualAdmin

from . import services
from .models import Event, Registration


class RegistrationInline(admin.TabularInline):
    model = Registration
    extra = 0
    fields = ("user", "status", "payment_status", "checked_in_at", "created_at")
    readonly_fields = fields
    can_delete = False


@admin.register(Event)
class EventAdmin(BilingualAdmin):
    list_display = ("slug", "origin", "status", "starts_at", "city", "registered_count", "capacity", "organizer")
    list_filter = ("origin", "status", "category", "is_online")
    search_fields = ("slug", "title", "organizer__username")
    raw_id_fields = ("organizer", "approved_by")
    readonly_fields = ("registered_count", "approved_by", "approved_at", "reminder_sent_at")
    inlines = [RegistrationInline]
    actions = ["approve_as_official", "remove_events"]

    @admin.action(description="Approve as official COAN event")
    def approve_as_official(self, request: HttpRequest, queryset: QuerySet[Event]) -> None:
        for event in queryset.filter(origin=Event.Origin.COMMUNITY):
            services.approve_event(request.user, event)
        self.message_user(request, "Approved.", messages.SUCCESS)

    @admin.action(description="Remove (moderation)")
    def remove_events(self, request: HttpRequest, queryset: QuerySet[Event]) -> None:
        for event in queryset:
            services.remove_event(request.user, event)
        self.message_user(request, "Removed.", messages.SUCCESS)
