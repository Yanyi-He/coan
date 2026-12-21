from django.contrib import admin
from django.utils import timezone

from .models import OutboxMessage, TermTranslation


@admin.register(OutboxMessage)
class OutboxMessageAdmin(admin.ModelAdmin):
    """The outbox, read-only (docs/adr/0005-durable-runs-and-outbox.md). A message the relay gave up on
    (`dead`, alert CoanOutboxDead) can be sent again once its cause is fixed: consumers are idempotent."""

    list_display = ("id", "task", "status", "attempts", "available_at", "created_at", "sent_at", "last_error")
    list_filter = ("status", "task")
    search_fields = ("task", "request_id", "last_error")
    ordering = ("-id",)
    actions = ("send_again",)

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]

    def has_add_permission(self, request):
        return False

    @admin.action(description="Send again")
    def send_again(self, request, queryset):
        n = queryset.exclude(status=OutboxMessage.Status.SENT).update(
            status=OutboxMessage.Status.PENDING, attempts=0, available_at=timezone.now(), last_error=""
        )
        self.message_user(request, f"{n} message(s) queued again; the relay sends them within a minute.")


class TranslationStateFilter(admin.SimpleListFilter):
    title = "translation"
    parameter_name = "translation"

    def lookups(self, request, model_admin):
        return [("one", "One language only"), ("failed", "Needs staff"), ("both", "Both languages")]

    def queryset(self, request, queryset):
        from django.db.models import Q

        if self.value() == "one":
            return queryset.filter(langs__len=1)
        if self.value() == "failed":
            return queryset.filter(Q(translations__en__state="failed") | Q(translations__zh__state="failed"))
        if self.value() == "both":
            return queryset.filter(langs__len=2)
        return queryset


class TranslatableAdmin(admin.ModelAdmin):
    """Shows the original and its translation side by side (apps.core.translation). Editing the
    translation stores it as a person's translation, which machine translation never replaces."""

    translation_actions = ("translate_again",)

    def get_actions(self, request):
        actions = super().get_actions(request)
        for name in self.translation_actions:
            func = getattr(type(self), name)
            actions[name] = (func, name, func.short_description)
        return actions

    def get_list_filter(self, request):
        return (*super().get_list_filter(request), TranslationStateFilter)

    def get_readonly_fields(self, request, obj=None):
        return (*super().get_readonly_fields(request, obj), "langs", "translation_status")

    def get_exclude(self, request, obj=None):
        return (*(super().get_exclude(request, obj) or ()), "translations")

    @staticmethod
    def _target(obj) -> str:
        return "zh" if obj.source_language == "en" else "en"

    def get_form(self, request, obj=None, change=False, **kwargs):
        from django import forms
        from django.db import models

        if kwargs.get("fields"):
            kwargs["fields"] = [f for f in kwargs["fields"] if not f.startswith("tr_")]
        form = super().get_form(request, obj, change=change, **kwargs)
        if obj is None or not obj.has_text():
            return form
        entry = (obj.translations or {}).get(self._target(obj)) or {}
        extra = {}
        for name in obj.TRANSLATED_FIELDS:
            long = isinstance(obj._meta.get_field(name), models.TextField)
            widget = forms.Textarea(attrs={"rows": 6, "cols": 90}) if long else forms.TextInput(attrs={"size": 90})
            extra[f"tr_{name}"] = forms.CharField(
                label=f"{name} ({self._target(obj)})",
                required=False,
                initial=(entry.get("f") or {}).get(name, ""),
                widget=widget,
            )
        return type(f"{form.__name__}Translated", (form,), extra)

    def get_fieldsets(self, request, obj=None):
        fieldsets = [
            (name, {**opts, "fields": [f for f in opts["fields"] if not str(f).startswith("tr_")]})
            for name, opts in super().get_fieldsets(request, obj)
        ]
        if obj is not None and obj.has_text():
            fields = [f"tr_{name}" for name in obj.TRANSLATED_FIELDS]
            fieldsets.append((f"Translation into {self._target(obj)}", {"fields": ["translation_status", *fields]}))
        return fieldsets

    @admin.display(description="Status")
    def translation_status(self, obj) -> str:
        entry = (obj.translations or {}).get(self._target(obj)) or {}
        if obj.valid_translation(self._target(obj)):
            return "By a person" if entry.get("by") == "human" else "Machine translation"
        return {"pending": "Waiting", "failed": f"Needs staff: {entry.get('error', '')}"}.get(
            entry.get("state", ""), "Not translated"
        )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        from .translate import request_translation
        from .translation import set_human_translation

        edited = [n for n in form.changed_data if n.startswith("tr_")]
        if edited:
            fields = {name: form.cleaned_data.get(f"tr_{name}", "") for name in obj.TRANSLATED_FIELDS}
            set_human_translation(obj, self._target(obj), fields)
        else:
            obj.refresh_langs()
            type(obj).objects.filter(pk=obj.pk).update(langs=obj.langs)
            request_translation(obj)

    @admin.action(description="Translate again")
    def translate_again(self, request, queryset):
        from django.db import transaction

        from .translate import request_translation

        n = 0
        for obj in queryset:
            with transaction.atomic():
                kept = {k: v for k, v in (obj.translations or {}).items() if v.get("by") == "human"}
                obj.translations = kept
                obj.refresh_langs()
                type(obj).objects.filter(pk=obj.pk).update(translations=kept, langs=obj.langs)
                request_translation(obj)
            n += 1
        self.message_user(request, f"{n} item(s) queued for translation. A person's translations are kept.")


class BilingualAdmin(admin.ModelAdmin):
    """For models that keep both languages in one field (events, shop items). Saving fills the half
    nobody wrote; a half edited here counts as a person's from then on."""

    def get_readonly_fields(self, request, obj=None):
        return (*super().get_readonly_fields(request, obj), "translation_status")

    @admin.display(description="Translation")
    def translation_status(self, obj) -> str:
        if obj.pk is None:
            return "-"
        parts = []
        for lang in ("en", "zh"):
            entry = obj.translation_entry(lang)
            if not obj.gaps(lang):
                parts.append(f"{lang}: by a person")
            elif obj.is_filled(lang):
                parts.append(f"{lang}: machine translation")
            elif entry.get("state") == "failed":
                parts.append(f"{lang}: needs staff ({entry.get('error', '')})")
            else:
                parts.append(f"{lang}: waiting")
        return " · ".join(parts)

    def save_model(self, request, obj, form, change):
        from .translate import request_bilingual

        super().save_model(request, obj, form, change)
        request_bilingual(obj)


@admin.register(TermTranslation)
class TermTranslationAdmin(admin.ModelAdmin):
    """Job titles in Chinese (apps.jobs.titles). Correcting one marks it a person's version and
    copies it onto every posting with that title."""

    list_display = ("key", "text", "lang", "by", "created_at")
    list_filter = ("kind", "lang", "by")
    search_fields = ("key", "text")
    readonly_fields = ("kind", "key", "lang", "by", "created_at")

    def has_add_permission(self, request):
        return False

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if "text" in form.changed_data and obj.kind == TermTranslation.Kind.TITLE:
            from apps.jobs.titles import correct

            n = correct(obj)
            self.message_user(request, f"Updated {n} posting(s) with this title.")
