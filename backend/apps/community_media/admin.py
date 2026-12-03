from django.contrib import admin

from .models import OutboxEvent, ProcessingJob, Video, VideoReport


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    list_display = ["id", "title", "creator", "state", "created_at"]
    list_filter = ["state", "category", "language"]
    search_fields = ["title"]
    readonly_fields = [f.name for f in Video._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ProcessingJob)
class JobAdmin(admin.ModelAdmin):
    list_display = ["id", "video_id", "state", "attempts", "lease_version", "error_code"]
    list_filter = ["state"]
    readonly_fields = [f.name for f in ProcessingJob._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(OutboxEvent)
class OutboxAdmin(admin.ModelAdmin):
    list_display = ["id", "topic", "created_at", "attempts", "delivered_at"]
    readonly_fields = [f.name for f in OutboxEvent._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(VideoReport)
class ReportAdmin(admin.ModelAdmin):
    list_display = ["video_id", "reporter", "reason", "created_at"]
    readonly_fields = ["video", "reporter", "reason", "created_at"]

    def has_add_permission(self, request):
        return False
