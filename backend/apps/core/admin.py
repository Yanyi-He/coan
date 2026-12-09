from django.contrib import admin
from django.utils import timezone

from .models import OutboxMessage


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
