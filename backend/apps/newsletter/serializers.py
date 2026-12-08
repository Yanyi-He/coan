from __future__ import annotations

from rest_framework import serializers


class SubscribeSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    consent = serializers.BooleanField()
    consent_text = serializers.CharField(max_length=1000, trim_whitespace=True)
    source = serializers.CharField(max_length=40, required=False, default="footer")
    # Honeypot: hidden from people, filled in by bots. A non-empty value is accepted and dropped.
    website = serializers.CharField(required=False, allow_blank=True, max_length=200)

    def validate_consent(self, value: bool) -> bool:
        if not value:
            raise serializers.ValidationError("Consent is required to subscribe.")
        return value


class TokenSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=400)
