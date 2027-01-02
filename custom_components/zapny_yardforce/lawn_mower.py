"""The mower itself."""

from __future__ import annotations

from homeassistant.components.lawn_mower import (
    LawnMowerActivity,
    LawnMowerEntity,
    LawnMowerEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import MowerConfigEntry, MowerRuntimeData
from .entity import MowerEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MowerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the mower."""
    async_add_entities([YardForceMower(entry.runtime_data)])


class YardForceMower(MowerEntity, LawnMowerEntity):
    """The mower with its start, pause and dock actions."""

    _attr_name = None
    _attr_supported_features = (
        LawnMowerEntityFeature.START_MOWING
        | LawnMowerEntityFeature.PAUSE
        | LawnMowerEntityFeature.DOCK
    )

    def __init__(self, data: MowerRuntimeData) -> None:
        super().__init__(data.coordinator, "mower")
        self._schedule = data.schedule

    @property
    def activity(self) -> LawnMowerActivity | None:
        """Return what the mower is doing."""
        activity = self.coordinator.data.activity
        return None if activity is None else LawnMowerActivity(activity)

    async def async_start_mowing(self) -> None:
        """Start mowing."""
        await self._schedule.async_prepare_manual_run()
        await self.coordinator.async_execute(self.coordinator.client.start())

    async def async_pause(self) -> None:
        """Stop the mower where it is."""
        await self.coordinator.async_execute(self.coordinator.client.stop())

    async def async_dock(self) -> None:
        """Send the mower to the charging station."""
        await self.coordinator.async_execute(self.coordinator.client.dock())
        await self._schedule.async_docked_by_user()
