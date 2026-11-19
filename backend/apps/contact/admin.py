from django.contrib import admin

from .models import ContactMessage


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ["created_at", "name", "email", "topic", "status", "lang"]
    list_filter = ["status", "topic", "lang"]
    search_fields = ["name", "email", "message"]
    readonly_fields = ["user", "name", "email", "topic", "message", "lang", "created_at", "updated_at"]
    fields = [*readonly_fields, "status", "notes"]
    date_hierarchy = "created_at"

    def has_add_permission(self, request):  # messages only arrive through the form
        return False
