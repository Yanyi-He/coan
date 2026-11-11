from __future__ import annotations

from typing import Any

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from apps.core.exceptions import Conflict, DomainError
from apps.core.tasks import queue_email

from . import signals
from .avatars import default_preset_for
from .models import User

VERIFY_SALT = "coan.accounts.verify-email"
VERIFY_MAX_AGE = 60 * 60 * 48
PROFILE_FIELDS = {
    "display_name",
    "bio",
    "city",
    "province",
    "arrived_year",
    "preferred_language",
    "marketing_opt_in",
    "avatar_preset",
}


@transaction.atomic
def register_user(
    *,
    email: str,
    username: str,
    password: str,
    display_name: str = "",
    preferred_language: str = "zh",
    referral_code: str | None = None,
    avatar_preset: str = "",
) -> User:
    referrer = None
    if referral_code:
        referrer = User.objects.filter(referral_code=referral_code.upper()).first()
    try:
        user = User.objects.create_user(
            username=username,
            email=email.lower(),
            password=password,
            display_name=display_name or username,
            preferred_language=preferred_language,
            referred_by=referrer,
            avatar_preset=avatar_preset or default_preset_for(username),
        )
    except IntegrityError as exc:
        raise Conflict("An account with this email or username already exists.", code="account_exists") from exc
    signals.user_registered.send(sender=User, user=user)
    send_verification_email(user)
    return user


def make_verification_token(user: User) -> str:
    return signing.dumps({"uid": user.pk, "email": user.email}, salt=VERIFY_SALT)


def send_verification_email(user: User) -> None:
    token = make_verification_token(user)
    queue_email(
        "verify_email",
        user.email,
        user.preferred_language,
        {
            "name": user.name,
            "cta_url": f"{settings.SITE_URL}/{user.preferred_language}/verify-email?token={token}",
            "cta_label": "验证邮箱" if user.preferred_language == "zh" else "Confirm email",
        },
    )


@transaction.atomic
def verify_email(token: str) -> User:
    try:
        data = signing.loads(token, salt=VERIFY_SALT, max_age=VERIFY_MAX_AGE)
    except signing.SignatureExpired as exc:
        raise DomainError("This link has expired. Request a new one.", code="token_expired") from exc
    except signing.BadSignature as exc:
        raise DomainError("This link is invalid.", code="token_invalid") from exc

    user = User.objects.select_for_update().get(pk=data["uid"])
    if user.email != data["email"]:
        raise DomainError("This link is no longer valid.", code="token_invalid")
    if user.email_verified_at is None:
        user.email_verified_at = timezone.now()
        user.save(update_fields=["email_verified_at"])
        signals.email_verified.send(sender=User, user=user)
    return user


def request_password_reset(email: str) -> None:
    """Always succeeds from the caller's perspective to avoid account enumeration."""
    user = User.objects.filter(email__iexact=email, is_active=True).first()
    if not user:
        return
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    queue_email(
        "password_reset",
        user.email,
        user.preferred_language,
        {
            "name": user.name,
            "cta_url": f"{settings.SITE_URL}/{user.preferred_language}/reset-password?uid={uid}&token={token}",
            "cta_label": "重置密码" if user.preferred_language == "zh" else "Reset password",
        },
    )


def reset_password(uid: str, token: str, new_password: str) -> User:
    try:
        user = User.objects.get(pk=force_str(urlsafe_base64_decode(uid)))
    except (User.DoesNotExist, ValueError, TypeError) as exc:
        raise DomainError("This link is invalid.", code="token_invalid") from exc
    if not default_token_generator.check_token(user, token):
        raise DomainError("This link is invalid or has expired.", code="token_invalid")
    user.set_password(new_password)
    user.save(update_fields=["password"])
    return user


@transaction.atomic
def update_profile(user: User, data: dict[str, Any], *, avatar: Any = None) -> User:
    was_complete = user.profile_is_complete
    changed = [k for k, v in data.items() if k in PROFILE_FIELDS and getattr(user, k) != v]
    for key in changed:
        setattr(user, key, data[key])
    if data.get("avatar_preset") and user.avatar:
        # Choosing a cartoon avatar replaces an uploaded photo (the file is kept in storage).
        user.avatar = ""
        changed.append("avatar")
    if avatar is not None:
        user.avatar = avatar
        changed.append("avatar")
    if not changed:
        return user
    user.save(update_fields=[*changed])
    signals.profile_updated.send(sender=User, user=user, fields=changed)
    if not was_complete and user.profile_is_complete:
        signals.profile_completed.send(sender=User, user=user)
    return user
