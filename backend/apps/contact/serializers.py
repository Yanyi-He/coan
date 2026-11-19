from __future__ import annotations

from rest_framework import serializers

from .models import ContactMessage

MESSAGE_MIN = 10
MESSAGE_MAX = 4000


class ContactMessageSerializer(serializers.ModelSerializer):
    consent = serializers.BooleanField(write_only=True)
    # Honeypot: hidden from people, filled in by bots. A non-empty value is accepted and dropped.
    website = serializers.CharField(write_only=True, required=False, allow_blank=True, max_length=200)
    message = serializers.CharField(min_length=MESSAGE_MIN, max_length=MESSAGE_MAX, trim_whitespace=True)
    name = serializers.CharField(min_length=1, max_length=80, trim_whitespace=True)

    class Meta:
        model = ContactMessage
        fields = ["id", "name", "email", "topic", "message", "consent", "website", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_consent(self, value: bool) -> bool:
        if not value:
            raise serializers.ValidationError("Please agree to how we handle your message.")
        return value
