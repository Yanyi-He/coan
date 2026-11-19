"""Cartoon avatar library: people (Open Peeps by Pablo Stanley, CC0 1.0) and animals drawn
for COAN in the same style.

The SVGs live in the frontend at /avatars/<id>.svg (frontend/scripts/generate-avatars.mjs);
the backend only needs to know which ids are valid and how to build the URL.
"""

from __future__ import annotations

import hashlib

PEOPLE_PRESETS: tuple[str, ...] = tuple(f"peep-{i:02d}" for i in range(1, 25))
ANIMALS = "cat dog rabbit bear panda fox elephant hippo dinosaur lion koala raccoon beaver moose penguin frog"
ANIMAL_PRESETS: tuple[str, ...] = tuple(f"animal-{name}" for name in ANIMALS.split())
AVATAR_PRESETS: tuple[str, ...] = PEOPLE_PRESETS + ANIMAL_PRESETS


def preset_url(preset: str) -> str | None:
    return f"/avatars/{preset}.svg" if preset in AVATAR_PRESETS else None


def default_preset_for(username: str) -> str:
    """Stable per username, so a member who skips the picker still gets a friendly face.

    Drawn from the people only, so adding the animals did not change anyone's default.
    """
    digest = hashlib.sha256(username.lower().encode()).digest()
    return PEOPLE_PRESETS[digest[0] % len(PEOPLE_PRESETS)]
