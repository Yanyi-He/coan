from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest

from apps.core.admin import TranslatableAdmin
from apps.core.exceptions import DomainError

from . import services
from .models import Match, MatchRequest, MentorshipProfile


@admin.register(MentorshipProfile)
class MentorshipProfileAdmin(TranslatableAdmin):
    list_display = ("user", "role", "headline", "city", "capacity", "is_open", "listed", "created_at")
    list_filter = ("role", "is_open", ("public_consent_at", admin.EmptyFieldListFilter), "is_sample", "industry")
    search_fields = ("user__username", "user__display_name", "headline", "occupation")
    exclude = ("contact_value",)  # encrypted contact details stay out of the admin UI
    actions = ("match_selected",)

    @admin.display(boolean=True, description="Public")
    def listed(self, obj: MentorshipProfile) -> bool:
        return obj.is_public

    @admin.action(description="Match the selected mentor and mentee (emails both)")
    def match_selected(self, request: HttpRequest, queryset: QuerySet[MentorshipProfile]) -> None:
        mentors = [p for p in queryset if p.role == MentorshipProfile.Role.MENTOR]
        mentees = [p for p in queryset if p.role == MentorshipProfile.Role.MENTEE]
        if len(mentors) != 1 or len(mentees) != 1:
            self.message_user(request, "Select exactly one mentor and one mentee.", messages.ERROR)
            return
        try:
            match = services.staff_match(mentors[0].pk, mentees[0].pk, by=request.user)
        except DomainError as exc:
            self.message_user(request, str(exc.detail), messages.ERROR)
            return
        self.message_user(
            request,
            f"Matched {match.mentor_profile.user} with {match.mentee_profile.user}. "
            "Both have been emailed each other's contact details.",
            messages.SUCCESS,
        )


@admin.register(MatchRequest)
class MatchRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "mentee_profile", "mentor_profile", "status", "created_at")
    list_filter = ("status",)


@admin.register(Match)
class MatchAdmin(admin.ModelAdmin):
    list_display = ("id", "mentor_profile", "mentee_profile", "status", "arranged_by", "started_at", "ended_at")
    list_filter = ("status",)
    readonly_fields = ("arranged_by",)
