from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "display_name", "role", "email_verified_at", "date_joined")
    list_filter = ("role", "is_staff", "is_active", "preferred_language", "province")
    search_fields = ("username", "email", "display_name")
    fieldsets = (
        *BaseUserAdmin.fieldsets,
        (
            "COAN profile",
            {
                "fields": (
                    "display_name",
                    "avatar",
                    "bio",
                    "city",
                    "province",
                    "arrived_year",
                    "preferred_language",
                    "role",
                    "email_verified_at",
                    "referral_code",
                    "referred_by",
                    "marketing_opt_in",
                )
            },
        ),
    )
    raw_id_fields = ("referred_by",)
