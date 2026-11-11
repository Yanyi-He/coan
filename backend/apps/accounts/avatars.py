"""Cartoon avatar library (Open Peeps by Pablo Stanley, CC0 1.0).

The SVGs live in the frontend at /avatars/<id>.svg (frontend/scripts/generate-avatars.mjs);
the backend only needs to know which ids are valid and how to build the URL.
"""

from __future__ import annotations

import hashlib

AVATAR_PRESETS: tuple[str, ...] = tuple(f"peep-{i:02d}" for i in range(1, 25))


def preset_url(preset: str) -> str | None:
    return f"/avatars/{preset}.svg" if preset in AVATAR_PRESETS else None


def default_preset_for(username: str) -> str:
    """Stable per username, so a member who skips the picker still gets a friendly face."""
    digest = hashlib.sha256(username.lower().encode()).digest()
    return AVATAR_PRESETS[digest[0] % len(AVATAR_PRESETS)]
