"""Settings of the mower with a choice of values."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import MowerConfigEntry
from .entity import SettingDescription, SettingEntity, async_add_settings
from .mowap import Command

PARALLEL_UPDATES = 0

SIGNALS = {"s1": 1, "s2": 2}
_SIGNAL_NAMES = {number: name for name, number in SIGNALS.items()}


@dataclass(frozen=True, kw_only=True)
class SettingSelectDescription(SettingDescription[str], SelectEntityDescription):
    """A setting with a choice of values."""


SETTINGS = (
    SettingSelectDescription(
        key="boundary_signal",
        translation_key="boundary_signal",
        options=list(SIGNALS),
        value=lambda data: _SIGNAL_NAMES.get(data.boundary_signal),
        change=lambda client, option: client.set_boundary_signal(SIGNALS[option]),
        read=Command.GET_BOUNDARY_SIGNAL,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MowerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the selects."""
    async_add_settings(entry, async_add_entities, SettingSelect, SETTINGS)


class SettingSelect(SettingEntity[str], SelectEntity):
    """A setting with a choice of values."""

    @property
    def current_option(self) -> str | None:
        """Return the value the mower reports."""
        return self._value

    async def async_select_option(self, option: str) -> None:
        """Change the value."""
        await self._async_change(option)
