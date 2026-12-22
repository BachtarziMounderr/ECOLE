"""Appearance of a school's spaces: main colour and welcome photo (stored in `schools.settings`).

Values are keys of a closed list, never free colours or URLs: the web app maps each key to its
CSS variables (validated contrast, self-hosted licensed photos), so a school cannot break the
contrast of the interface nor load a third-party image.
"""

from typing import Any, Literal, get_args

from pydantic import BaseModel

Accent = Literal["petrole", "indigo", "bordeaux", "sapin", "outremer", "ardoise"]
Photo = Literal["library", "classroom", "desk"]
ACCENTS: tuple[str, ...] = get_args(Accent)
PHOTOS: tuple[str, ...] = get_args(Photo)
SETTINGS_KEY = "appearance"


class Appearance(BaseModel):
    accent: Accent = "petrole"
    photo: Photo = "library"


def appearance_of(settings: dict[str, Any] | None) -> Appearance:
    """Unknown or missing stored values fall back to the defaults, one field at a time."""
    raw = (settings or {}).get(SETTINGS_KEY) or {}
    accent = raw.get("accent") if isinstance(raw, dict) else None
    photo = raw.get("photo") if isinstance(raw, dict) else None
    return Appearance.model_validate(
        {
            **({"accent": accent} if accent in ACCENTS else {}),
            **({"photo": photo} if photo in PHOTOS else {}),
        }
    )
