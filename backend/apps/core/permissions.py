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
