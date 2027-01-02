"""The sidebar panel, the dashboard card and the websocket commands they use."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.loader import async_get_integration
import voluptuous as vol

from .const import DOMAIN, SIGNAL_SCHEDULES_CHANGED
from .coordinator import MowerConfigEntry
from .schedule import DAYS_SCHEMA

PANEL_URL = "zapny-yardforce"
_SCRIPT_URL = f"/{DOMAIN}/schedule.js"
_SCRIPT_PATH = Path(__file__).parent / "frontend" / "schedule.js"


async def _module_url(hass: HomeAssistant) -> str:
    version = (await async_get_integration(hass, DOMAIN)).version
    return f"{_SCRIPT_URL}?v={version}"


async def async_setup_frontend(hass: HomeAssistant) -> None:
    """Prepare everything the panel and the card need. Runs once."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(_SCRIPT_URL, str(_SCRIPT_PATH), cache_headers=True)]
    )
    # Loaded on every page, so the card needs no dashboard resource.
    frontend.add_extra_js_url(hass, await _module_url(hass))
    websocket_api.async_register_command(hass, _ws_subscribe)
    websocket_api.async_register_command(hass, _ws_save)
    websocket_api.async_register_command(hass, _ws_mower_schedule)


async def async_show_panel(hass: HomeAssistant) -> None:
    """Add the panel to the sidebar unless it is there."""
    if PANEL_URL in hass.data.get(frontend.DATA_PANELS, {}):
        return
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name="zapny-yardforce-panel",
        sidebar_title="Kosenie" if hass.config.language == "sk" else "Mowing",
        sidebar_icon="mdi:robot-mower",
        module_url=await _module_url(hass),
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


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/schedules"})
@callback
def _ws_subscribe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send the schedules of all mowers, now and after every change.

    Open to all users, because the card may be on a dashboard of the whole household.
    """

    @callback
    def send(*_: Any) -> None:
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        connection.send_event(msg["id"], [_describe(entry) for entry in entries])

    @callback
    def entry_changed(_: Any, entry: ConfigEntry) -> None:
        if entry.domain == DOMAIN:
            send()

    unsubscribes = (
        async_dispatcher_connect(hass, SIGNAL_SCHEDULES_CHANGED, send),
        async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, entry_changed),
    )

    @callback
    def unsubscribe() -> None:
        for remove in unsubscribes:
            remove()

    connection.subscriptions[msg["id"]] = unsubscribe
    connection.send_result(msg["id"])
    send()


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/schedule/save",
        vol.Required("entry_id"): str,
        vol.Optional("enabled"): bool,
        vol.Optional("days"): DAYS_SCHEMA,
        vol.Optional("skip_next"): bool,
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
    if "skip_next" in msg:
        await schedule.async_set_skip(msg["skip_next"])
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
    """Return the mower's own schedule, or null if it has none or cannot be read."""
    if (entry := _get_entry(hass, connection, msg)) is None:
        return
    result = None
    if entry.runtime_data.schedule.hours.taken is None:
        result = await entry.runtime_data.coordinator.async_read_mower_schedule()
    connection.send_result(msg["id"], result)
