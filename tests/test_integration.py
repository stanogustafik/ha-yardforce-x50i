"""The integration inside a real Home Assistant core, against the simulated mower."""

from datetime import timedelta
import json
from pathlib import Path

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState, ConfigFlowResult
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.zapny_yardforce.const import DOMAIN
from custom_components.zapny_yardforce.mowap import ErrorCode, StateCode

from .conftest import address, choose_model, value, wait_until
from .simulator import SimulatedMower

pytestmark = pytest.mark.usefixtures("fast_client")

MOWER = "lawn_mower.yard_force_x50i"
BATTERY = "sensor.yard_force_x50i_battery"
STATE = "sensor.yard_force_x50i_state"
FAULT = "sensor.yard_force_x50i_last_fault"
CHARGING = "binary_sensor.yard_force_x50i_charging"

TRANSLATIONS = Path(__file__).parent.parent / f"custom_components/{DOMAIN}/translations"


async def poll(hass: HomeAssistant) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_entities(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert entry.state is ConfigEntryState.LOADED
    assert value(hass, MOWER) == "paused"
    assert value(hass, BATTERY) == "77"
    assert value(hass, STATE) == "standby"
    assert value(hass, FAULT) == "unknown"
    assert value(hass, CHARGING) == "off"
    registry = er.async_get(hass)
    await wait_until(
        lambda: len(er.async_entries_for_config_entry(registry, entry.entry_id)) == 16
    )
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert [device.sw_version for device in devices] == ["V1.02"]


@pytest.mark.parametrize(
    ("action", "command", "activity"),
    [
        ("start_mowing", 0x05, "mowing"),
        ("pause", 0x29, "paused"),
        ("dock", 0x06, "returning"),
    ],
)
async def test_actions(
    hass: HomeAssistant,
    mower: SimulatedMower,
    entry: MockConfigEntry,
    action: str,
    command: int,
    activity: str,
) -> None:
    mower.received.clear()
    await hass.services.async_call(
        "lawn_mower", action, {"entity_id": MOWER}, blocking=True
    )
    await wait_until(lambda: value(hass, MOWER) == activity)
    assert mower.commands.count(command) == 1


async def test_unconfirmed_action_fails(
    hass: HomeAssistant, mower: SimulatedMower, entry: MockConfigEntry
) -> None:
    mower.silent_commands = {0x05}
    with pytest.raises(HomeAssistantError) as error:
        await hass.services.async_call(
            "lawn_mower", "start_mowing", {"entity_id": MOWER}, blocking=True
        )
    assert error.value.translation_key == "no_reply"
    assert mower.commands.count(0x05) == 1


async def test_pushed_values(
    hass: HomeAssistant, mower: SimulatedMower, entry: MockConfigEntry
) -> None:
    mower.set_state(StateCode.CHARGING)
    mower.push(0x82, bytes([ErrorCode.LIFTED]))
    await wait_until(lambda: value(hass, FAULT) == "lifted")
    assert value(hass, MOWER) == "docked"
    assert value(hass, CHARGING) == "on"


async def test_lost_connection_recovers(
    hass: HomeAssistant, mower: SimulatedMower, entry: MockConfigEntry
) -> None:
    mower.disconnect()
    await wait_until(lambda: value(hass, MOWER) == STATE_UNAVAILABLE)
    mower.state = StateCode.CUTTING
    await poll(hass)
    await wait_until(lambda: value(hass, MOWER) == "mowing")


async def test_silent_mower_becomes_unavailable(
    hass: HomeAssistant, mower: SimulatedMower, entry: MockConfigEntry
) -> None:
    mower.silent_commands = set(range(256))
    await poll(hass)
    await wait_until(lambda: value(hass, MOWER) == STATE_UNAVAILABLE)


async def test_unload_closes_the_connection(
    hass: HomeAssistant, mower: SimulatedMower, entry: MockConfigEntry
) -> None:
    connection = entry.runtime_data.coordinator.client
    assert connection.connected
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert not connection.connected


async def test_setup_is_retried(hass: HomeAssistant, mower: SimulatedMower) -> None:
    data = address(mower)
    await mower.__aexit__()
    config_entry = MockConfigEntry(domain=DOMAIN, data=data)
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def start_local_flow(hass: HomeAssistant) -> ConfigFlowResult:
    menu = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert menu["type"] is FlowResultType.MENU
    return await hass.config_entries.flow.async_configure(
        menu["flow_id"], {"next_step_id": "local"}
    )


@pytest.mark.parametrize("reports_mac", [True, False])
async def test_add_mower(
    hass: HomeAssistant, mower: SimulatedMower, reports_mac: bool
) -> None:
    if not reports_mac:
        mower.mac = bytes(6)
    flow = await start_local_flow(hass)
    assert flow["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], address(mower)
    )
    result = await choose_model(hass, result)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == address(mower)
    assert result["result"].unique_id == ("a1:b2:c3:d4:e5:f6" if reports_mac else None)
    assert value(hass, BATTERY) == "77"
    assert 0x05 not in mower.commands

    flow = await start_local_flow(hass)
    again = await hass.config_entries.flow.async_configure(
        flow["flow_id"], address(mower)
    )
    assert again["reason"] == "already_configured"


async def test_add_mower_errors(hass: HomeAssistant, mower: SimulatedMower) -> None:
    mower.silent_commands = set(range(256))
    flow = await start_local_flow(hass)
    flow = await hass.config_entries.flow.async_configure(
        flow["flow_id"], address(mower)
    )
    assert flow["errors"] == {"base": "no_reply"}
    mower_address = address(mower)
    await mower.__aexit__()
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], mower_address
    )
    assert result["errors"] == {"base": "cannot_connect"}


async def test_change_address(
    hass: HomeAssistant, mower: SimulatedMower, entry: MockConfigEntry
) -> None:
    async with SimulatedMower() as moved:
        moved.mac = bytes.fromhex("000000000001")
        flow = await entry.start_reconfigure_flow(hass)
        result = await hass.config_entries.flow.async_configure(
            flow["flow_id"], address(moved)
        )
        assert result["reason"] == "another_mower"

        moved.mac = mower.mac
        flow = await entry.start_reconfigure_flow(hass)
        result = await hass.config_entries.flow.async_configure(
            flow["flow_id"], address(moved)
        )
        await hass.async_block_till_done()
        assert result["reason"] == "reconfigure_successful"
        assert entry.data == address(moved)
        assert await hass.config_entries.async_unload(entry.entry_id)


def keys(tree: dict | str) -> dict | None:
    return {k: keys(v) for k, v in tree.items()} if isinstance(tree, dict) else None


def test_translations_are_complete() -> None:
    english = json.loads((TRANSLATIONS / "en.json").read_text())
    slovak = json.loads((TRANSLATIONS / "sk.json").read_text())
    assert keys(english) == keys(slovak)
    sensors = english["entity"]["sensor"]
    assert set(sensors["state"]["state"]) == {code.name.lower() for code in StateCode}
    assert set(sensors["last_fault"]["state"]) == {
        code.name.lower() for code in ErrorCode
    }


async def test_rain_options(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    options = {"model": "x50i", "weather": "weather.home", "drying_time": 90}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], options
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options == options
    assert entry.state is ConfigEntryState.LOADED


def device_model(hass: HomeAssistant, entry: MockConfigEntry) -> tuple:
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return device.name, device.model


async def test_add_another_model(hass: HomeAssistant, mower: SimulatedMower) -> None:
    flow = await start_local_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], address(mower)
    )
    assert not hass.config_entries.async_entries(DOMAIN)
    result = await choose_model(hass, result, "amiro_400i")
    name = ("Yard Force AMIRO 400i", "AMIRO 400i")
    assert device_model(hass, result["result"]) == name
    assert value(hass, "lawn_mower.yard_force_amiro_400i") == "paused"
    width = "number.yard_force_amiro_400i_edge_width"
    await wait_until(lambda: hass.states.get(width) is not None)
    assert hass.states.get(width).attributes["max"] == 50


@pytest.mark.parametrize(
    ("title", "renamed"),
    [("Yard Force X50i", "Yard Force X80i"), ("Zahrada", "Zahrada")],
)
async def test_change_model(
    hass: HomeAssistant, entry: MockConfigEntry, title: str, renamed: str
) -> None:
    """An entry from before 0.7.0 has no model and is an X50i."""
    hass.config_entries.async_update_entry(entry, title=title)
    assert device_model(hass, entry) == ("Yard Force X50i", "X50i")
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"model": "x80i", "drying_time": 120}
    )
    await hass.async_block_till_done()
    assert device_model(hass, entry) == (renamed, "X80i")
    assert value(hass, MOWER) == "paused"  # the entities keep their IDs
