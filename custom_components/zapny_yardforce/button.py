"""Button that sets the clock of the mower."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import MowerConfigEntry, MowerCoordinator
from .entity import MowerEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MowerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the button."""
    async_add_entities([SetClockButton(entry.runtime_data.coordinator)])


class SetClockButton(MowerEntity, ButtonEntity):
    """Gives the mower the date and time of Home Assistant."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "set_clock"

    def __init__(self, coordinator: MowerCoordinator) -> None:
        super().__init__(coordinator, "set_clock")

    async def async_press(self) -> None:
        """Set the clock."""
        await self.coordinator.async_change(
            self.coordinator.client.set_clock(dt_util.now())
        )
