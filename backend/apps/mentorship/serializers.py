from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.accounts.avatars import AVATAR_PRESETS
from apps.core.i18n import get_request_lang
from apps.core.places import city_in
from apps.core.serializers import UserSummarySerializer

from .models import TOPICS, Match, MatchRequest, MentorshipProfile

LANGS = ("zh", "en", "yue", "fr")


class ProfileWriteSerializer(serializers.ModelSerializer):
    languages = serializers.ListField(child=serializers.ChoiceField(choices=LANGS), min_length=1)
    offers = serializers.ListField(child=serializers.ChoiceField(choices=TOPICS), required=False, max_length=8)
    needs = serializers.ListField(child=serializers.ChoiceField(choices=TOPICS), required=False, max_length=8)
    contact_value = serializers.CharField(max_length=120)
    # Account-level fields shown on the public card, editable from the application form
    display_name = serializers.CharField(max_length=60, required=False, write_only=True)
    avatar_preset = serializers.ChoiceField(choices=AVATAR_PRESETS, required=False, allow_blank=True, write_only=True)
    public_consent = serializers.BooleanField(required=False, write_only=True)

    class Meta:
        model = MentorshipProfile
        fields = [
            "headline",
            "education",
            "occupation",
            "industry",
            "immigration_status",
            "gender",
            "age_range",
            "city",
            "province",
            "years_in_canada",
            "languages",
            "offers",
            "needs",
            "bio",
            "contact_method",
            "contact_value",
            "capacity",
            "is_open",
            "display_name",
            "avatar_preset",
            "public_consent",
        ]


class OwnProfileSerializer(ProfileWriteSerializer):
    id = serializers.IntegerField(read_only=True)
    role = serializers.CharField(read_only=True)
    public_consent_at = serializers.DateTimeField(read_only=True)

    class Meta(ProfileWriteSerializer.Meta):
        fields = ["id", "role", *ProfileWriteSerializer.Meta.fields, "public_consent_at", "created_at"]


class InterfaceLanguageMixin:
    """Public cards show headline, occupation, introduction and city in the interface language (the
    original or its translation; see apps.core.translation) and say when the text is machine-translated."""

    def to_representation(self, obj: MentorshipProfile) -> dict[str, Any]:
        data = super().to_representation(obj)  # type: ignore[misc]
        lang = get_request_lang(self.context.get("request"))  # type: ignore[attr-defined]
        for field in obj.TRANSLATED_FIELDS:
            if field in data:
                data[field] = obj.text_in(field, lang)
        if "city" in data:
            data["city"] = city_in(obj.city, lang)
        data["machine_translated"] = obj.machine_translated(lang)
        return data


class MentorCardSerializer(InterfaceLanguageMixin, serializers.ModelSerializer):
    """Mentor card for the directory and recommendations.

    Carries the same public fields as PublicProfileSerializer (plus capacity), so a mentor's
    education, age, gender, status and contact details never leave the server.
    """

    user = UserSummarySerializer(read_only=True)
    active_matches = serializers.IntegerField(read_only=True, default=0)
    spots_left = serializers.SerializerMethodField()
    demo = serializers.BooleanField(source="is_sample", read_only=True)

    class Meta:
        model = MentorshipProfile
        fields = [
            "id",
            "user",
            "headline",
            "occupation",
            "industry",
            "city",
            "province",
            "years_in_canada",
            "languages",
            "offers",
            "bio",
            "capacity",
            "active_matches",
            "spots_left",
            "is_open",
            "demo",
        ]

    def get_spots_left(self, obj: MentorshipProfile) -> int:
        return max(obj.capacity - getattr(obj, "active_matches", 0), 0)


class PublicProfileSerializer(InterfaceLanguageMixin, serializers.ModelSerializer):
    """A card in the public directory, for either role.

    Shows only what the member agreed to publish: nickname and avatar (via `user`), headline,
    introduction, the topics they offer or need, occupation, city, languages and years in
    Canada. Contact details, gender, age, education and immigration status are never included.
    """

    user = UserSummarySerializer(read_only=True)
    topics = serializers.SerializerMethodField()
    spots_left = serializers.SerializerMethodField()
    demo = serializers.BooleanField(source="is_sample", read_only=True)

    class Meta:
        model = MentorshipProfile
        fields = [
            "id",
            "role",
            "user",
            "headline",
            "bio",
            "topics",
            "occupation",
            "industry",
            "city",
            "province",
            "languages",
            "years_in_canada",
            "is_open",
            "spots_left",
            "created_at",
            "demo",
        ]

    def get_topics(self, obj: MentorshipProfile) -> list[str]:
        return list(obj.offers if obj.role == MentorshipProfile.Role.MENTOR else obj.needs)

    def get_spots_left(self, obj: MentorshipProfile) -> int | None:
        if obj.role != MentorshipProfile.Role.MENTOR:
            return None
        return max(obj.capacity - getattr(obj, "active_matches", 0), 0)


class RecommendedMentorSerializer(serializers.Serializer):
    def to_representation(self, item: tuple[MentorshipProfile, float, dict[str, float]]) -> dict[str, Any]:
        profile, total, parts = item
        return {
            **MentorCardSerializer(profile, context=self.context).data,
            "match_score": total,
            "match_breakdown": parts,
        }


class ProfileBriefSerializer(serializers.ModelSerializer):
    user = UserSummarySerializer(read_only=True)

    class Meta:
        model = MentorshipProfile
        fields = ["id", "role", "user", "headline", "occupation", "industry", "city", "needs", "offers"]


class MatchRequestSerializer(serializers.ModelSerializer):
    mentor = ProfileBriefSerializer(source="mentor_profile", read_only=True)
    mentee = ProfileBriefSerializer(source="mentee_profile", read_only=True)

    class Meta:
        model = MatchRequest
        fields = ["id", "mentor", "mentee", "message", "status", "created_at", "responded_at"]


class MatchSerializer(serializers.ModelSerializer):
    my_role = serializers.SerializerMethodField()
    partner = serializers.SerializerMethodField()

    class Meta:
        model = Match
        fields = [
            "id",
            "status",
            "my_role",
            "partner",
            "started_at",
            "ended_at",
            "mentor_confirmed",
            "mentee_confirmed",
        ]

    def _me_is_mentor(self, obj: Match) -> bool:
        return self.context["request"].user.pk == obj.mentor_profile.user_id

    def get_my_role(self, obj: Match) -> str:
        return "mentor" if self._me_is_mentor(obj) else "mentee"

    def get_partner(self, obj: Match) -> dict[str, Any]:
        partner = obj.mentee_profile if self._me_is_mentor(obj) else obj.mentor_profile
        data = ProfileBriefSerializer(partner).data
        if obj.status == Match.Status.ACTIVE:  # contact details only while the match is live
            data["contact_method"] = partner.contact_method
            data["contact_value"] = partner.contact_value
        return data
