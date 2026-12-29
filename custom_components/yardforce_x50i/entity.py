"""Base of all entities of the mower."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.const import EntityCategory
from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity, EntityDescription
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import MowerConfigEntry, MowerCoordinator
from .models import model_name
from .mowap import Command, MowerClient, MowerData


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
            model=model_name(coordinator.config_entry.options),
            sw_version=coordinator.data.firmware or None,
        )


@dataclass(frozen=True, kw_only=True)
class SettingDescription[T](EntityDescription):
    """A setting stored in the mower."""

    entity_category: EntityCategory | None = EntityCategory.CONFIG
    value: Callable[[MowerData], T | None]
    change: Callable[[MowerClient, T], Any]
    read: Command


class SettingEntity[T](MowerEntity):
    """A setting stored in the mower. Shows what the mower reports."""

    entity_description: SettingDescription[T]

    def __init__(
        self, coordinator: MowerCoordinator, description: SettingDescription[T]
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def _value(self) -> T | None:
        return self.entity_description.value(self.coordinator.data)

    async def _async_change(self, value: T) -> None:
        description = self.entity_description
        await self.coordinator.async_change(
            description.change(self.coordinator.client, value), description.read
        )


@callback
def async_add_settings(
    entry: MowerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    create: Callable[[MowerCoordinator, Any], Entity],
    descriptions: tuple[SettingDescription[Any], ...],
) -> None:
    """Add each setting once the mower reports it, as mowers may lack some."""
    coordinator = entry.runtime_data.coordinator
    missing = list(descriptions)

    @callback
    def add_known() -> None:
        known = [d for d in missing if d.value(coordinator.data) is not None]
        for description in known:
            missing.remove(description)
        if known:
            async_add_entities(create(coordinator, d) for d in known)

    add_known()
    entry.async_on_unload(coordinator.async_add_listener(add_known))
