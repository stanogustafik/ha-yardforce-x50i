"""The mowers that can be chosen.

They share the MOWAP app according to their manuals. Only the X50i was tried with this
integration.
"""

from __future__ import annotations

from collections.abc import Mapping
import re
from typing import Any

from .const import CONF_MODEL

DEFAULT_MODEL = "x50i"
MODELS = {
    "x50i": "X50i",
    "x60i": "X60i",
    "x80i": "X80i",
    "x100i": "X100i",
    "amiro_350i": "AMIRO 350i",
    "amiro_400i": "AMIRO 400i",
}


def model_name(options: Mapping[str, Any]) -> str:
    """Name the chosen model. Entries from before 0.7.0 have none and are an X50i."""
    return MODELS.get(options.get(CONF_MODEL, DEFAULT_MODEL), MODELS[DEFAULT_MODEL])


def entry_title(options: Mapping[str, Any]) -> str:
    """Name a mower until the user renames it."""
    return f"Yard Force {model_name(options)}"


def recognize_model(text: str) -> str | None:
    """Find a known model in what the cloud calls the mower."""
    for key, name in MODELS.items():
        pattern = re.escape(name).replace(r"\ ", r"[\s_-]*")
        if re.search(rf"(?<![a-z0-9]){pattern}(?![a-z0-9])", text, re.IGNORECASE):
            return key
    return None
