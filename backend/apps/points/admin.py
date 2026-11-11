from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest

from . import services
from .models import PointAccount, PointRule, PointTransaction


@admin.register(PointRule)
class PointRuleAdmin(admin.ModelAdmin):
    list_display = ("code", "amount", "daily_cap", "lifetime_cap", "is_active")
    list_editable = ("amount", "daily_cap", "lifetime_cap", "is_active")

    def save_model(self, request: HttpRequest, obj: PointRule, form, change) -> None:  # type: ignore[no-untyped-def]
        super().save_model(request, obj, form, change)
        services.invalidate_rule_cache()


@admin.register(PointAccount)
class PointAccountAdmin(admin.ModelAdmin):
    list_display = ("user", "balance", "lifetime_earned", "level", "checkin_streak", "updated_at")
    search_fields = ("user__username", "user__email")
    readonly_fields = ("balance", "lifetime_earned", "checkin_streak")
    actions = ["reconcile"]

    @admin.action(description="Check ledger vs balance")
    def reconcile(self, request: HttpRequest, queryset: QuerySet[PointAccount]) -> None:
        drift = []
        for account in queryset.select_related("user"):
            balance, ledger = services.reconcile(account.user)
            if balance != ledger:
                drift.append(f"{account.user}: balance {balance} ≠ ledger {ledger}")
        if drift:
            self.message_user(request, "; ".join(drift), messages.WARNING)
        else:
            self.message_user(request, "All selected accounts reconcile.", messages.SUCCESS)


@admin.register(PointTransaction)
class PointTransactionAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "rule_code", "delta", "balance_after", "ref_type", "ref_id")
    list_filter = ("rule_code",)
    search_fields = ("user__username", "idempotency_key")
    readonly_fields = [f.name for f in PointTransaction._meta.fields]

    def has_change_permission(self, request: HttpRequest, obj=None) -> bool:  # type: ignore[no-untyped-def]
        return False  # the ledger is append-only
