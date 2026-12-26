"""Base of all entities of the mower."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import MowerCoordinator


class MowerEntity(CoordinatorEntity[MowerCoordinator]):
    """An entity that belongs to the mower device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: MowerCoordinator, key: str) -> None:
        super().__init__(coordinator)
        # Not every mower reports its MAC, and the entry keeps its ID for good.
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name=coordinator.config_entry.title,
            manufacturer="Yard Force",
            model="X50i",
            sw_version=coordinator.data.firmware or None,
        )
