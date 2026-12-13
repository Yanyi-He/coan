from __future__ import annotations

import itertools
from typing import Any

import pytest

_seq = itertools.count(1)


@pytest.fixture
def make_user(db: Any):
    from django.contrib.auth import get_user_model

    from apps.accounts import signals

    def factory(**overrides: Any):
        from django.utils import timezone

        n = next(_seq)
        # Members are verified unless a test says otherwise: most features need a verified email
        overrides.setdefault("email_verified_at", timezone.now())
        user = get_user_model().objects.create_user(
            username=overrides.pop("username", f"member{n}"),
            email=overrides.pop("email", f"member{n}@example.com"),
            password="a-strong-password-1",
            **overrides,
        )
        signals.user_registered.send(sender=type(user), user=user)  # opens the points account (+100)
        return user

    return factory


@pytest.fixture
def staff(make_user):
    return make_user(is_staff=True, role="staff")
