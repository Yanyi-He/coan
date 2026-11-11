from django.contrib import admin
from django.http import HttpRequest

from .models import AgentFeedback, AgentTurn, BanditState, KnowledgeDocument
from .runtime_factory import bump_kb_version


@admin.register(KnowledgeDocument)
class KnowledgeDocumentAdmin(admin.ModelAdmin):
    list_display = ("slug", "topic", "reviewed_at", "needs_review", "is_active")
    list_filter = ("topic", "needs_review", "is_active")
    search_fields = ("slug",)

    def save_model(self, request: HttpRequest, obj: KnowledgeDocument, form, change) -> None:  # type: ignore[no-untyped-def]
        super().save_model(request, obj, form, change)
        bump_kb_version()


@admin.register(AgentTurn)
class AgentTurnAdmin(admin.ModelAdmin):
    list_display = ("id", "created_at", "arm", "propensity", "reward", "rating", "revised", "latency_ms")
    list_filter = ("arm", "rating", "revised", "policy_name")
    search_fields = ("query",)
    readonly_fields = [f.name for f in AgentTurn._meta.fields]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False


@admin.register(AgentFeedback)
class AgentFeedbackAdmin(admin.ModelAdmin):
    list_display = ("turn", "rating", "reasons", "created_at")
    list_filter = ("rating",)


@admin.register(BanditState)
class BanditStateAdmin(admin.ModelAdmin):
    list_display = ("policy_name", "version", "updated_at")
    readonly_fields = ("policy_name", "version", "state", "updated_at")
