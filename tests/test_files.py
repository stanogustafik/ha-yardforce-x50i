"""Checks of the files that existing installations depend on."""

import json
from pathlib import Path
from typing import Any

import pytest

INTEGRATION = Path(__file__).parents[1] / "custom_components" / "zapny_yardforce"


def read(name: str) -> Any:
    return json.loads((INTEGRATION / name).read_text(encoding="utf-8"))


def keys(value: Any, path: str = "") -> set[str]:
    """Return the paths of all texts."""
    if not isinstance(value, dict):
        return {path}
    return {
        found for key, item in value.items() for found in keys(item, f"{path}/{key}")
    }


def test_domain_stays() -> None:
    """A different domain would lose the mowers that are already set up."""
    assert read("manifest.json")["domain"] == INTEGRATION.name == "zapny_yardforce"


def test_languages_have_the_same_texts() -> None:
    assert keys(read("translations/en.json")) == keys(read("translations/sk.json"))


@pytest.mark.parametrize("platform", ["button", "number", "select", "sensor", "switch"])
def test_icons_belong_to_entities(platform: str) -> None:
    names = read("translations/en.json")["entity"][platform]
    icons = read("icons.json")["entity"][platform]
    assert icons.keys() == names.keys()
    for key, icon in icons.items():
        states = names[key].get("state", {"off": ""})
        assert icon.get("state", {}).keys() <= states.keys()
