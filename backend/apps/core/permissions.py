from typing import Any

from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request


def is_moderator(user: Any) -> bool:
    if not (user and user.is_authenticated):
        return False
    return bool(user.is_staff or getattr(user, "role", "") in {"moderator", "staff"})


class IsStaff(BasePermission):
    def has_permission(self, request: Request, view: Any) -> bool:
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)


class IsModerator(BasePermission):
    def has_permission(self, request: Request, view: Any) -> bool:
        return is_moderator(request.user)


class IsAuthorOrModeratorOrReadOnly(BasePermission):
    """Object-level: authors edit their own content; moderators can edit anything."""

    author_attr = "author"

    def has_object_permission(self, request: Request, view: Any, obj: Any) -> bool:
        if request.method in SAFE_METHODS:
            return True
        owner = getattr(obj, getattr(view, "author_attr", self.author_attr), None)
        return owner == request.user or is_moderator(request.user)


def ensure_verified(user: Any) -> None:
    """Writing anything others can see, spending points or using the model needs a verified email.

    Raised from the service layer, so every entry point (API, admin actions, tests) gets the same rule.
    Staff accounts are created by an administrator and skip the check.
    """
    from apps.core.exceptions import DomainError

    if not (user and user.is_authenticated):
        raise DomainError("Sign in first.", code="not_authenticated", status_code=401)
    if not user.is_active:
        raise DomainError("Your account is not active.", code="inactive", status_code=403)
    if user.is_staff or getattr(user, "email_verified_at", None) is not None:
        return
    raise DomainError("Verify your email address first.", code="email_unverified", status_code=403)
