from __future__ import annotations

from typing import Any

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from apps.core.i18n import get_request_lang
from apps.core.images import clean_image
from apps.core.names import display_name_for, has_han
from apps.core.places import city_in

from .avatars import AVATAR_PRESETS
from .models import User

AVATAR_MAX_SIDE = 512  # shown at 96px at most; 512 covers 4x screens


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField()
    username = serializers.RegexField(
        r"^[A-Za-z0-9_]{3,30}$", error_messages={"invalid": "Use 3–30 letters, numbers or underscores."}
    )
    password = serializers.CharField(write_only=True, min_length=10, max_length=128)
    display_name = serializers.CharField(max_length=60, required=False, allow_blank=True)
    preferred_language = serializers.ChoiceField(choices=User.Language.choices, default="en")
    referral_code = serializers.CharField(max_length=12, required=False, allow_blank=True)
    avatar_preset = serializers.ChoiceField(choices=AVATAR_PRESETS, required=False, allow_blank=True)
    accept_terms = serializers.BooleanField()

    def validate_accept_terms(self, value: bool) -> bool:
        if not value:
            raise serializers.ValidationError("You must accept the community guidelines.")
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        validate_password(attrs["password"], User(username=attrs["username"], email=attrs["email"]))
        return attrs


class LoginSerializer(TokenObtainPairSerializer):
    """Accepts username or email in the `username` field and returns the user payload."""

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        data = super().validate(attrs)
        data["user"] = MeSerializer(self.user, context=self.context).data
        return data


class MeSerializer(serializers.ModelSerializer):
    avatar = serializers.SerializerMethodField()
    avatar_preset = serializers.CharField(source="effective_avatar_preset", read_only=True)
    points = serializers.SerializerMethodField()
    is_moderator = serializers.BooleanField(read_only=True)
    email_verified = serializers.BooleanField(source="is_email_verified", read_only=True)
    profile_complete = serializers.BooleanField(source="profile_is_complete", read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "display_name",
            "name_latin",
            "avatar",
            "avatar_preset",
            "bio",
            "city",
            "province",
            "arrived_year",
            "preferred_language",
            "role",
            "is_staff",
            "is_moderator",
            "email_verified",
            "profile_complete",
            "referral_code",
            "marketing_opt_in",
            "date_joined",
            "points",
        ]
        read_only_fields = fields

    def get_avatar(self, obj: User) -> str | None:
        return obj.avatar_url

    def get_points(self, obj: User) -> dict[str, Any] | None:
        account = getattr(obj, "point_account", None)
        if not account:
            return None
        return {
            "balance": account.balance,
            "lifetime": account.lifetime_earned,
            "level": account.level,
            "next_level_at": account.next_level_at,
        }


class ProfileUpdateSerializer(serializers.Serializer):
    display_name = serializers.CharField(max_length=60, required=False)
    name_latin = serializers.CharField(max_length=60, required=False, allow_blank=True)

    def validate_name_latin(self, value: str) -> str:
        if has_han(value):
            raise serializers.ValidationError("Use Latin letters: this is how your name appears on the English site.")
        return value.strip()

    bio = serializers.CharField(max_length=280, required=False, allow_blank=True)
    city = serializers.CharField(max_length=80, required=False, allow_blank=True)
    province = serializers.ChoiceField(
        choices=User._meta.get_field("province").choices, required=False, allow_blank=True
    )
    arrived_year = serializers.IntegerField(min_value=1950, max_value=2100, required=False, allow_null=True)
    preferred_language = serializers.ChoiceField(choices=User.Language.choices, required=False)
    marketing_opt_in = serializers.BooleanField(required=False)
    avatar_preset = serializers.ChoiceField(choices=AVATAR_PRESETS, required=False)


class AvatarSerializer(serializers.Serializer):
    avatar = serializers.ImageField()

    def validate_avatar(self, value: Any) -> Any:
        if value.size > settings.MAX_IMAGE_UPLOAD_BYTES:
            raise serializers.ValidationError("Images must be 5 MB or smaller.")
        # Decoded and re-encoded: the type comes from the bytes, and EXIF/GPS never reaches storage
        return clean_image(value, max_side=AVATAR_MAX_SIDE)


class PublicUserSerializer(serializers.ModelSerializer):
    avatar = serializers.SerializerMethodField()
    level = serializers.CharField(source="point_account.level", read_only=True, default=None)
    karma = serializers.IntegerField(read_only=True, default=0)
    post_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "display_name",
            "avatar",
            "bio",
            "city",
            "province",
            "date_joined",
            "level",
            "karma",
            "post_count",
            "role",
        ]

    def get_avatar(self, obj: User) -> str | None:
        return obj.avatar_url

    def to_representation(self, obj: User) -> dict[str, Any]:
        data = super().to_representation(obj)
        lang = get_request_lang(self.context.get("request"))
        data["bio"], data["city"] = obj.text_in("bio", lang), city_in(obj.city, lang)
        data["display_name"] = display_name_for(obj, lang)
        data["machine_translated"] = bool(data["bio"]) and obj.machine_translated(lang)
        return data


class TokenSerializer(serializers.Serializer):
    token = serializers.CharField()


class EmailSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    password = serializers.CharField(min_length=10, max_length=128)

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField()
    new_password = serializers.CharField(min_length=10, max_length=128)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        user = self.context["request"].user
        if not user.check_password(attrs["current_password"]):
            raise serializers.ValidationError({"current_password": "Incorrect password."})
        validate_password(attrs["new_password"], user)
        return attrs


class DeleteAccountSerializer(serializers.Serializer):
    password = serializers.CharField(max_length=128, trim_whitespace=False)
