from __future__ import annotations

from django.contrib import admin, messages

from .models import CrawlRun, JobPosting, JobSource
from .services import invalidate_summary


@admin.register(JobSource)
class JobSourceAdmin(admin.ModelAdmin):
    list_display = [
        "company",
        "kind",
        "key",
        "is_active",
        "last_status",
        "last_run_at",
        "consecutive_failures",
        "verified_at",
    ]
    list_filter = ["kind", "is_active", "last_status"]
    search_fields = ["company", "key"]
    actions = ["crawl_now", "activate"]

    @admin.action(description="Crawl the selected sources now")
    def crawl_now(self, request, queryset):  # type: ignore[no-untyped-def]
        from .tasks import crawl_source

        for source in queryset:
            crawl_source.delay(source.pk)
        messages.info(request, f"Queued {queryset.count()} crawl(s).")

    @admin.action(description="Turn on and reset the failure count")
    def activate(self, request, queryset):  # type: ignore[no-untyped-def]
        queryset.update(is_active=True, consecutive_failures=0)


@admin.register(JobPosting)
class JobPostingAdmin(admin.ModelAdmin):
    list_display = [
        "title",
        "company",
        "category",
        "category_source",
        "city",
        "province",
        "country",
        "status",
        "is_pinned",
        "posted_at",
    ]
    list_filter = ["status", "category", "category_source", "country", "remote", "is_pinned", "source__kind"]
    search_fields = ["title", "company", "city"]
    readonly_fields = [
        "source",
        "external_id",
        "content_hash",
        "dedupe_key",
        "canonical",
        "first_seen_at",
        "last_seen_at",
        "missed_runs",
    ]
    list_editable = ["is_pinned"]
    actions = ["hide", "show"]

    def save_model(self, request, obj, form, change):  # type: ignore[no-untyped-def]
        if change and "category" in form.changed_data:
            obj.category_source = JobPosting.CategorySource.STAFF  # crawls won't overwrite a staff choice
        super().save_model(request, obj, form, change)
        invalidate_summary()

    @admin.action(description="Hide from the site")
    def hide(self, request, queryset):  # type: ignore[no-untyped-def]
        queryset.update(status=JobPosting.Status.HIDDEN)
        invalidate_summary()

    @admin.action(description="Show again (active)")
    def show(self, request, queryset):  # type: ignore[no-untyped-def]
        queryset.update(status=JobPosting.Status.ACTIVE, missed_runs=0)
        invalidate_summary()


@admin.register(CrawlRun)
class CrawlRunAdmin(admin.ModelAdmin):
    list_display = ["source", "started_at", "status", "fetched", "kept", "created", "updated", "expired"]
    list_filter = ["status", "source__kind"]
    readonly_fields = [f.name for f in CrawlRun._meta.fields]

    def has_add_permission(self, request):  # type: ignore[no-untyped-def]
        return False
