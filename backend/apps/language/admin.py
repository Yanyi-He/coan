from __future__ import annotations

from django import forms
from django.contrib import admin, messages
from django.core.cache import cache
from django.utils import timezone

from . import services
from .models import DailyExpression, ReadingSource, SpeakingRequest, SpeakingWeek, WeeklyRead
from .pipeline.schemas import WeeklyPayload
from .pipeline.verify import verify_full_text, verify_guided
from .selectors import today
from .views import EXPRESSIONS_KEY


@admin.register(DailyExpression)
class DailyExpressionAdmin(admin.ModelAdmin):
    list_display = ["phrase", "category", "register", "origin_certainty", "reviewed", "is_active"]
    list_filter = ["category", "register", "origin_certainty", "reviewed", "is_active"]
    search_fields = ["phrase", "meaning_en", "meaning_zh"]
    actions = ["mark_reviewed"]

    def save_model(self, request, obj, form, change):  # type: ignore[no-untyped-def]
        super().save_model(request, obj, form, change)
        cache.delete(EXPRESSIONS_KEY.format(day=today().isoformat()))

    @admin.action(description="Mark as reviewed (shown on the site)")
    def mark_reviewed(self, request, queryset):  # type: ignore[no-untyped-def]
        queryset.update(reviewed=True)
        cache.delete(EXPRESSIONS_KEY.format(day=today().isoformat()))


@admin.register(ReadingSource)
class ReadingSourceAdmin(admin.ModelAdmin):
    list_display = ["key", "name", "mode", "license", "is_active", "verified_at"]
    list_filter = ["mode", "is_active"]


@admin.register(WeeklyRead)
class WeeklyReadAdmin(admin.ModelAdmin):
    list_display = ["week", "mode", "title", "status", "model", "input_tokens", "output_tokens"]
    list_filter = ["status", "mode"]
    readonly_fields = [
        "source_text",
        "checks",
        "model",
        "prompt_version",
        "input_tokens",
        "output_tokens",
        "published_on",
    ]
    actions = ["publish", "reject"]

    def save_model(self, request, obj, form, change):  # type: ignore[no-untyped-def]
        # Edits are checked again; a payload that fails can't stay published
        problems = self._problems(obj)
        obj.checks = {**(obj.checks or {}), "problems": problems}
        if problems and obj.status == WeeklyRead.Status.PUBLISHED:
            obj.status = WeeklyRead.Status.DRAFT
            messages.warning(request, f"Kept as draft: {len(problems)} problem(s) remain.")
        super().save_model(request, obj, form, change)

    @staticmethod
    def _problems(obj: WeeklyRead) -> list[str]:
        try:
            payload = WeeklyPayload.model_validate(obj.payload)
        except Exception as exc:  # pydantic validation error
            return [f"payload: {exc}"[:500]]
        if obj.mode == "guided":
            return verify_guided(payload, obj.source_text)
        return verify_full_text(payload, obj.source_text)

    @admin.action(description="Publish (only if the checks pass)")
    def publish(self, request, queryset):  # type: ignore[no-untyped-def]
        for obj in queryset:
            problems = self._problems(obj)
            if problems:
                messages.error(request, f"{obj}: {problems[0]}")
                continue
            obj.status, obj.published_on, obj.checks = WeeklyRead.Status.PUBLISHED, timezone.now(), {"problems": []}
            obj.save()

    @admin.action(description="Reject")
    def reject(self, request, queryset):  # type: ignore[no-untyped-def]
        queryset.update(status=WeeklyRead.Status.REJECTED)


@admin.register(SpeakingWeek)
class SpeakingWeekAdmin(admin.ModelAdmin):
    list_display = ["week", "capacity", "taken"]
    readonly_fields = ["taken"]


class AssignForm(forms.Form):
    partner_name = forms.CharField(max_length=120)


@admin.register(SpeakingRequest)
class SpeakingRequestAdmin(admin.ModelAdmin):
    list_display = ["created_at", "user", "week", "level", "status", "partner_name", "scheduled_for"]
    list_filter = ["status", "level", "week"]
    readonly_fields = ["user", "week", "topic", "level", "availability", "points_txn", "created_at"]
    fields = [*readonly_fields, "status", "partner_name", "partner_user", "scheduled_for", "notes"]

    def save_model(self, request, obj, form, change):  # type: ignore[no-untyped-def]
        assigning = change and obj.partner_name and "partner_name" in form.changed_data
        if assigning:
            services.assign(
                obj, partner_name=obj.partner_name, partner_user=obj.partner_user, scheduled_for=obj.scheduled_for
            )
            obj.refresh_from_db()
            obj.notes = form.cleaned_data.get("notes", obj.notes)
            obj.save(update_fields=["notes", "updated_at"])
            messages.info(request, "Partner assigned; the member has been emailed.")
            return
        super().save_model(request, obj, form, change)

    def has_add_permission(self, request):  # type: ignore[no-untyped-def]
        return False
