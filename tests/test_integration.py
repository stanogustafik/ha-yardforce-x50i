"""The integration inside a real Home Assistant core, against the simulated mower."""

import asyncio
from collections.abc import Callable
from datetime import timedelta
import json
from pathlib import Path

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT, STATE_UNAVAILABLE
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

from custom_components.yardforce_x50i.const import DOMAIN
from custom_components.yardforce_x50i.mowap import ErrorCode, StateCode, client

from .simulator import SimulatedMower

MOWER = "lawn_mower.yard_force_x50i"
BATTERY = "sensor.yard_force_x50i_battery"
STATE = "sensor.yard_force_x50i_state"
FAULT = "sensor.yard_force_x50i_last_fault"
CHARGING = "binary_sensor.yard_force_x50i_charging"

TRANSLATIONS = Path(__file__).parent.parent / f"custom_components/{DOMAIN}/translations"


@pytest.fixture(autouse=True)
def fast_client(monkeypatch: pytest.MonkeyPatch) -> None:
    defaults = client.MowerClient.__init__.__kwdefaults__
    monkeypatch.setitem(defaults, "command_gap", 0)
    monkeypatch.setitem(defaults, "reply_timeout", 0.1)


def address(mower: SimulatedMower) -> dict[str, str | int]:
    return {CONF_HOST: mower.host, CONF_PORT: mower.port}


@pytest.fixture
async def entry(hass: HomeAssistant, mower: SimulatedMower) -> MockConfigEntry:
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        title="Yard Force X50i",
        data=address(mower),
        unique_id="a1:b2:c3:d4:e5:f6",
    )
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


def value(hass: HomeAssistant, entity_id: str) -> str:
    state = hass.states.get(entity_id)
    assert state, f"{entity_id} does not exist"
    return state.state


async def wait_until(condition: Callable[[], bool]) -> None:
    async with asyncio.timeout(3):
        while not condition():  # noqa: ASYNC110
            await asyncio.sleep(0.005)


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
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert len(entities) == 5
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
    connection = entry.runtime_data.client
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


@pytest.mark.parametrize("reports_mac", [True, False])
async def test_add_mower(
    hass: HomeAssistant, mower: SimulatedMower, reports_mac: bool
) -> None:
    if not reports_mac:
        mower.mac = bytes(6)
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert flow["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], address(mower)
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == address(mower)
    assert result["result"].unique_id == ("a1:b2:c3:d4:e5:f6" if reports_mac else None)
    assert value(hass, BATTERY) == "77"
    assert 0x05 not in mower.commands

    again = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=address(mower)
    )
    assert again["reason"] == "already_configured"


async def test_add_mower_errors(hass: HomeAssistant, mower: SimulatedMower) -> None:
    mower.silent_commands = set(range(256))
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=address(mower)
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
