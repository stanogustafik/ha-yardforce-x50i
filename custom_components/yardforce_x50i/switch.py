"""Switch for the mowing schedule."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import MowerConfigEntry, MowerRuntimeData
from .entity import MowerEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MowerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the schedule switch."""
    async_add_entities([ScheduleSwitch(entry.runtime_data)])


class ScheduleSwitch(MowerEntity, SwitchEntity):
    """Whether Home Assistant starts the mower by the schedule."""

    _attr_translation_key = "schedule"

    def __init__(self, runtime: MowerRuntimeData) -> None:
        super().__init__(runtime.coordinator, "schedule")
        self._schedule = runtime.schedule

    @property
    def available(self) -> bool:
        """The schedule belongs to Home Assistant, so it is always available."""
        return True

    @property
    def is_on(self) -> bool:
        """Return whether the schedule is on."""
        return self._schedule.enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the schedule on."""
        await self._schedule.async_set_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the schedule off."""
        await self._schedule.async_set_enabled(False)
