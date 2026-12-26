"""Yard Force X50i for Home Assistant."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import MowerConfigEntry, MowerCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.LAWN_MOWER, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: MowerConfigEntry) -> bool:
    """Set up one mower."""
    coordinator = MowerCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MowerConfigEntry) -> bool:
    """Unload one mower. The coordinator closes the connection by itself."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
