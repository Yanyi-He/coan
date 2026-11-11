from __future__ import annotations

from rest_framework import serializers

from .models import Role, VolunteerApplication


class VolunteerApplicationSerializer(serializers.ModelSerializer):
    roles = serializers.ListField(
        child=serializers.ChoiceField(choices=Role.choices), min_length=1, max_length=len(Role.choices)
    )
    consent = serializers.BooleanField(write_only=True)

    class Meta:
        model = VolunteerApplication
        fields = [
            "id",
            "name",
            "email",
            "roles",
            "languages",
            "availability",
            "city",
            "portfolio_url",
            "message",
            "consent",
            "status",
            "created_at",
        ]
        read_only_fields = ["id", "status", "created_at"]
        extra_kwargs = {"message": {"min_length": 20}}

    def validate_name(self, value: str) -> str:
        value = " ".join(value.split())
        if len(value) < 2:
            raise serializers.ValidationError("Enter your name.")
        return value

    def validate_email(self, value: str) -> str:
        return value.strip().lower()

    def validate_consent(self, value: bool) -> bool:
        if not value:
            raise serializers.ValidationError("Please agree to how we use your details.")
        return value
