from __future__ import annotations

import os
from typing import Any

from rest_framework import serializers

from .models import OPEN_ROLES, VolunteerApplication
from .resume import validate_resume


class VolunteerApplicationSerializer(serializers.ModelSerializer):
    roles = serializers.ListField(
        child=serializers.ChoiceField(choices=[(r.value, r.label) for r in OPEN_ROLES]),
        min_length=1,
        max_length=len(OPEN_ROLES),
    )
    consent = serializers.BooleanField(write_only=True)
    # Like most applicant-tracking forms: attach a file, or type the résumé in.
    resume = serializers.FileField(write_only=True, required=False, allow_empty_file=False, max_length=200)
    resume_text = serializers.CharField(write_only=True, required=False, allow_blank=True, max_length=10000)
    has_resume = serializers.BooleanField(read_only=True)

    class Meta:
        model = VolunteerApplication
        fields = [
            "id",
            "name",
            "email",
            "phone",
            "roles",
            "languages",
            "availability",
            "city",
            "portfolio_url",
            "resume",
            "resume_text",
            "has_resume",
            "consent",
            "status",
            "created_at",
        ]
        read_only_fields = ["id", "status", "created_at"]

    def validate_name(self, value: str) -> str:
        value = " ".join(value.split())
        if len(value) < 2:
            raise serializers.ValidationError("Enter your name.")
        return value

    def validate_email(self, value: str) -> str:
        return value.strip().lower()

    def validate_phone(self, value: str) -> str:
        value = value.strip()
        digits = sum(c.isdigit() for c in value)
        if value and (digits < 7 or any(c not in "0123456789+-() ." for c in value)):
            raise serializers.ValidationError("Enter a phone number, or leave it blank.")
        return value

    def validate_resume(self, value: Any) -> Any:
        return validate_resume(value)

    def validate_resume_text(self, value: str) -> str:
        return value.strip()

    def validate_consent(self, value: bool) -> bool:
        if not value:
            raise serializers.ValidationError("Please agree to how we use your details.")
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        text = attrs.get("resume_text", "")
        if not attrs.get("resume") and len(text) < 50:
            raise serializers.ValidationError(
                {"resume": ["Attach your résumé, or type it in (at least 50 characters)."]}, code="resume_required"
            )
        if attrs.get("resume"):
            attrs["resume_name"] = os.path.basename(attrs["resume"].name)[:200]
        return attrs
