from __future__ import annotations

import secrets

from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from apps.core.translation import Translatable

from .avatars import preset_url


def _referral_code() -> str:
    return secrets.token_urlsafe(6).replace("-", "").replace("_", "")[:8].upper()


def avatar_path(instance: User, filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower()
    return f"avatars/{instance.pk}/{secrets.token_hex(8)}.{ext}"


class Province(models.TextChoices):
    AB = "AB", "Alberta"
    BC = "BC", "British Columbia"
    MB = "MB", "Manitoba"
    NB = "NB", "New Brunswick"
    NL = "NL", "Newfoundland and Labrador"
    NS = "NS", "Nova Scotia"
    NT = "NT", "Northwest Territories"
    NU = "NU", "Nunavut"
    ON = "ON", "Ontario"
    PE = "PE", "Prince Edward Island"
    QC = "QC", "Quebec"
    SK = "SK", "Saskatchewan"
    YT = "YT", "Yukon"


class CoanUserManager(UserManager):
    def get_by_natural_key(self, username: str) -> User:
        """Allow login with either username or email, case-insensitively."""
        field = "email__iexact" if "@" in username else "username__iexact"
        return self.get(**{field: username})


class User(Translatable, AbstractUser):
    # The bio is shown in the interface language only (apps.core.translation); the city through apps.core.places
    TRANSLATED_FIELDS = ("bio",)
    SOURCE_LANGUAGE_FIELD = "bio_language"

    class Role(models.TextChoices):
        MEMBER = "member", _("Member")
        MODERATOR = "moderator", _("Moderator")
        STAFF = "staff", _("Staff")

    class Language(models.TextChoices):
        EN = "en", "English"
        ZH = "zh", "中文"

    email = models.EmailField(_("email address"), unique=True)
    display_name = models.CharField(max_length=60, blank=True)
    # How a Chinese nickname is spelled on the English site (pinyin by default, editable in settings)
    name_latin = models.CharField(max_length=60, blank=True)
    avatar = models.ImageField(upload_to=avatar_path, blank=True)
    avatar_preset = models.CharField(
        max_length=16, blank=True, help_text="Cartoon avatar id (peep-01 … peep-24); an uploaded photo takes precedence"
    )
    bio = models.CharField(max_length=280, blank=True)
    city = models.CharField(max_length=80, blank=True)
    bio_language = models.CharField(max_length=2, default="en")
    province = models.CharField(max_length=2, choices=Province.choices, blank=True)
    arrived_year = models.PositiveSmallIntegerField(null=True, blank=True)
    preferred_language = models.CharField(max_length=2, choices=Language.choices, default=Language.EN)
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.MEMBER)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    referral_code = models.CharField(max_length=12, unique=True, default=_referral_code)
    referred_by = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="referrals")
    marketing_opt_in = models.BooleanField(default=False)
    # Set when the member closes the account (apps.accounts.lifecycle); the row stays, emptied
    deleted_at = models.DateTimeField(null=True, blank=True)

    objects = CoanUserManager()

    REQUIRED_FIELDS = ["email"]

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("email"), name="accounts_user_email_ci_unique"),
            models.UniqueConstraint(Lower("username"), name="accounts_user_username_ci_unique"),
        ]

    def __str__(self) -> str:
        return self.display_name or self.username

    @property
    def name(self) -> str:
        return self.display_name or self.username

    @property
    def avatar_url(self) -> str | None:
        """Uploaded photo if there is one, otherwise the cartoon avatar the member chose.

        Members who never chose one get None: the site shows a monogram of their initials.
        Cartoon avatars are opt-in (2026-12), so a default face is never assigned.
        """
        if self.avatar:
            return self.avatar.url
        return preset_url(self.avatar_preset) if self.avatar_preset else None

    @property
    def effective_avatar_preset(self) -> str:
        return self.avatar_preset

    @property
    def is_moderator(self) -> bool:
        return self.is_staff or self.role in {self.Role.MODERATOR, self.Role.STAFF}

    @property
    def is_email_verified(self) -> bool:
        return self.email_verified_at is not None

    @property
    def profile_is_complete(self) -> bool:
        # A photo or a cartoon avatar the member has (been) assigned, not the computed fallback
        return bool((self.avatar or self.avatar_preset) and self.city and self.bio and self.display_name)
