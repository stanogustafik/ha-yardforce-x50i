"""The sidebar panel and the websocket commands it uses."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant, callback
from homeassistant.loader import async_get_integration
import voluptuous as vol

from .const import DOMAIN
from .coordinator import MowerConfigEntry
from .schedule import DAYS_SCHEMA

PANEL_URL = "yardforce-x50i"
_SCRIPT_URL = f"/{DOMAIN}/panel.js"
_SCRIPT_PATH = Path(__file__).parent / "frontend" / "panel.js"


async def async_setup_panel(hass: HomeAssistant) -> None:
    """Prepare everything the panel needs. Runs once."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(_SCRIPT_URL, str(_SCRIPT_PATH), cache_headers=True)]
    )
    websocket_api.async_register_command(hass, _ws_list)
    websocket_api.async_register_command(hass, _ws_save)
    websocket_api.async_register_command(hass, _ws_mower_schedule)


async def async_show_panel(hass: HomeAssistant) -> None:
    """Add the panel to the sidebar unless it is there."""
    if PANEL_URL in hass.data.get(frontend.DATA_PANELS, {}):
        return
    version = (await async_get_integration(hass, DOMAIN)).version
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name="yardforce-x50i-panel",
        sidebar_title="Kosenie" if hass.config.language == "sk" else "Mowing",
        sidebar_icon="mdi:robot-mower",
        module_url=f"{_SCRIPT_URL}?v={version}",
        require_admin=True,
    )


@callback
def async_hide_panel(hass: HomeAssistant) -> None:
    """Remove the panel from the sidebar."""
    frontend.async_remove_panel(hass, PANEL_URL)


def _describe(entry: MowerConfigEntry) -> dict[str, Any]:
    return {
        "entry_id": entry.entry_id,
        "title": entry.title,
        **entry.runtime_data.schedule.as_dict(),
    }


@callback
def _get_entry(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> MowerConfigEntry | None:
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        if entry.entry_id == msg["entry_id"]:
            return entry
    connection.send_error(
        msg["id"], websocket_api.ERR_NOT_FOUND, "The mower is not loaded"
    )
    return None


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/schedules"})
@callback
def _ws_list(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return the schedules of all mowers."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    connection.send_result(msg["id"], [_describe(entry) for entry in entries])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/schedule/save",
        vol.Required("entry_id"): str,
        vol.Optional("enabled"): bool,
        vol.Optional("days"): DAYS_SCHEMA,
    }
)
@websocket_api.async_response
async def _ws_save(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Change a schedule."""
    if (entry := _get_entry(hass, connection, msg)) is None:
        return
    schedule = entry.runtime_data.schedule
    if "days" in msg:
        await schedule.async_set_days(msg["days"])
    if "enabled" in msg:
        await schedule.async_set_enabled(msg["enabled"])
    connection.send_result(msg["id"], _describe(entry))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/mower_schedule",
        vol.Required("entry_id"): str,
    }
)
@websocket_api.async_response
async def _ws_mower_schedule(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return the schedule stored in the mower, or null if it cannot be read."""
    if (entry := _get_entry(hass, connection, msg)) is None:
        return
    result = await entry.runtime_data.coordinator.async_read_mower_schedule()
    connection.send_result(msg["id"], result)
