from __future__ import annotations

import csv

from django.contrib import admin, messages
from django.http import HttpResponse

from . import services
from .models import Delivery, Issue, Subscriber


@admin.register(Subscriber)
class SubscriberAdmin(admin.ModelAdmin):
    list_display = ["email", "lang", "status", "consent_source", "consented_at", "confirmed_at", "unsubscribed_at"]
    list_filter = ["status", "lang", "consent_source"]
    search_fields = ["email"]
    readonly_fields = [
        "consent_text",
        "consent_source",
        "consented_at",
        "confirm_sent_at",
        "confirmed_at",
        "unsubscribed_at",
    ]
    actions = ["export_csv"]

    @admin.action(description="Export selected as CSV (with consent records)")
    def export_csv(self, request, queryset):  # type: ignore[no-untyped-def]
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="newsletter-subscribers.csv"'
        writer = csv.writer(response)
        writer.writerow(["email", "lang", "status", "consent_source", "consented_at", "confirmed_at", "consent_text"])
        for s in queryset:
            writer.writerow(
                [s.email, s.lang, s.status, s.consent_source, s.consented_at, s.confirmed_at, s.consent_text]
            )
        return response


class DeliveryInline(admin.TabularInline):
    model = Delivery
    extra = 0
    can_delete = False
    readonly_fields = ["subscriber", "status", "sent_at", "error"]
    fields = readonly_fields


@admin.register(Issue)
class IssueAdmin(admin.ModelAdmin):
    list_display = ["subject_en", "subject_zh", "status", "queued_at", "sent_at"]
    list_filter = ["status"]
    readonly_fields = ["status", "queued_at", "sent_at", "created_by"]
    inlines = [DeliveryInline]
    actions = ["send_to_subscribers"]

    def save_model(self, request, obj, form, change):  # type: ignore[no-untyped-def]
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    @admin.action(description="Send to every confirmed subscriber (in daily batches)")
    def send_to_subscribers(self, request, queryset):  # type: ignore[no-untyped-def]
        from .tasks import deliver_pending

        total = sum(services.queue_issue(issue) for issue in queryset)
        deliver_pending.delay()
        messages.success(
            request, f"Queued {total} deliveries. Up to the daily limit go out now; the rest follow each day."
        )
