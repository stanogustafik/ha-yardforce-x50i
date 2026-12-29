"""Yardforce mowers for Home Assistant."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .coordinator import MowerConfigEntry, MowerCoordinator, MowerRuntimeData
from .panel import async_hide_panel, async_setup_frontend, async_show_panel
from .schedule import MowingSchedule, schedule_store

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.LAWN_MOWER,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up what all mowers share."""
    await async_setup_frontend(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: MowerConfigEntry) -> bool:
    """Set up one mower."""
    coordinator = MowerCoordinator(hass, entry)
    schedule = MowingSchedule(hass, coordinator)
    await schedule.async_load()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = MowerRuntimeData(coordinator, schedule)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(schedule.async_run())
    await async_show_panel(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MowerConfigEntry) -> bool:
    """Unload one mower. The coordinator closes the connection by itself."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded and not any(
        other is not entry for other in hass.config_entries.async_loaded_entries(DOMAIN)
    ):
        async_hide_panel(hass)
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: MowerConfigEntry) -> None:
    """Delete the schedule of a removed mower."""
    await schedule_store(hass, entry.entry_id).async_remove()
