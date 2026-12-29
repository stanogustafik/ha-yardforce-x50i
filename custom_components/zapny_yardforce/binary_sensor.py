"""Charging status."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import MowerConfigEntry, MowerCoordinator
from .entity import MowerEntity
from .mowap import StateCode

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MowerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the charging sensor."""
    async_add_entities([ChargingSensor(entry.runtime_data.coordinator)])


class ChargingSensor(MowerEntity, BinarySensorEntity):
    """Whether the battery is charging, according to the mower's state."""

    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING

    def __init__(self, coordinator: MowerCoordinator) -> None:
        super().__init__(coordinator, "charging")

    @property
    def is_on(self) -> bool | None:
        """Return whether the battery is charging."""
        if (state := self.coordinator.data.state) is None:
            return None
        return state is StateCode.CHARGING
