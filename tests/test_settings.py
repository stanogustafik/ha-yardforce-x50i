"""Settings stored in the mower."""

from datetime import datetime
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.zapny_yardforce.coordinator import MowerCoordinator

from .conftest import address, value, wait_until
from .simulator import SimulatedMower

pytestmark = pytest.mark.usefixtures("fast_client")

PREFIX = "yard_force_x50i"
DISTANCE = f"number.{PREFIX}_ultrasonic_sensor_distance"
WIDTH = f"number.{PREFIX}_edge_width"
DELAY = f"number.{PREFIX}_delay_after_rain"
CLOCK = f"button.{PREFIX}_synchronize_clock"


@pytest.fixture
async def coordinator(hass: HomeAssistant, entry: MockConfigEntry) -> MowerCoordinator:
    await wait_until(lambda: hass.states.get(DELAY) is not None)
    return entry.runtime_data.coordinator


async def call(hass: HomeAssistant, action: str, entity_id: str, **data: Any) -> None:
    domain = entity_id.split(".")[0]
    await hass.services.async_call(
        domain, action, {"entity_id": entity_id, **data}, blocking=True
    )


@pytest.mark.parametrize(
    ("name", "initial", "opcode", "off"),
    [
        ("ultrasonic_sensor", "off", 0x55, b"\x00"),
        ("edge_cutting", "on", 0x08, b"\x00"),
        ("rain_sensor", "on", 0x21, b"\x02"),
    ],
)
async def test_switches(
    hass: HomeAssistant,
    mower: SimulatedMower,
    coordinator: MowerCoordinator,
    name: str,
    initial: str,
    opcode: int,
    off: bytes,
) -> None:
    entity_id = f"switch.{PREFIX}_{name}"
    assert value(hass, entity_id) == initial
    await call(hass, "turn_on", entity_id)
    assert value(hass, entity_id) == "on"
    await call(hass, "turn_off", entity_id)
    assert value(hass, entity_id) == "off"
    sent = [raw[11:-1] for raw in mower.received if raw[3:5] == bytes((0, opcode))]
    assert sent == [b"\x01", off]


async def test_numbers(
    hass: HomeAssistant, mower: SimulatedMower, coordinator: MowerCoordinator
) -> None:
    assert value(hass, WIDTH) == "30"
    assert value(hass, DISTANCE) == "30"
    assert value(hass, DELAY) == "180"
    await call(hass, "set_value", WIDTH, value=20)
    assert value(hass, WIDTH) == "20"
    assert mower.values[0x09] == b"\x02"
    await call(hass, "set_value", DISTANCE, value=45)
    await call(hass, "set_value", DELAY, value=300)
    assert value(hass, DISTANCE) == "45"
    assert value(hass, DELAY) == "300"
    assert mower.values[0x32] == b"\x01\x2c"
    with pytest.raises(ServiceValidationError):
        await call(hass, "set_value", DISTANCE, value=61)


async def test_boundary_signal(
    hass: HomeAssistant, mower: SimulatedMower, coordinator: MowerCoordinator
) -> None:
    entity_id = f"select.{PREFIX}_boundary_signal"
    assert value(hass, entity_id) == "s1"
    await call(hass, "select_option", entity_id, option="s2")
    assert value(hass, entity_id) == "s2"
    assert mower.values[0x0B] == b"\x02"


async def test_shows_what_the_mower_kept(
    hass: HomeAssistant, mower: SimulatedMower, coordinator: MowerCoordinator
) -> None:
    mower.silent_commands = {0x57}
    with pytest.raises(HomeAssistantError):
        await call(hass, "set_value", DISTANCE, value=45)
    assert value(hass, DISTANCE) == "30"


async def test_clock(
    hass: HomeAssistant,
    mower: SimulatedMower,
    coordinator: MowerCoordinator,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2026, 12, 27, 20, 45, tzinfo=dt_util.UTC)
    monkeypatch.setattr(dt_util, "now", lambda time_zone=None: now)
    await call(hass, "press", CLOCK)
    assert mower.values[0x19] == bytes.fromhex("07EA0C1B")
    assert mower.values[0x1B] == bytes((20, 45))


async def test_change_made_in_the_app(
    hass: HomeAssistant, mower: SimulatedMower, coordinator: MowerCoordinator
) -> None:
    mower.values[0x56] = b"\x32"
    await coordinator.async_refresh()
    assert value(hass, DISTANCE) == "30"  # not due yet
    coordinator._settings_due = 0
    await coordinator.async_refresh()
    await wait_until(lambda: value(hass, DISTANCE) == "50")


async def test_missing_setting_has_no_entity(
    hass: HomeAssistant, mower: SimulatedMower, fast_client: None
) -> None:
    mower.silent_commands = {0x54, 0x56}
    config_entry = MockConfigEntry(
        domain="zapny_yardforce", title="Yard Force X50i", data=address(mower)
    )
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    coordinator = config_entry.runtime_data.coordinator
    for _ in range(4):
        await wait_until(lambda: coordinator._settings_task.done())
        await coordinator.async_refresh()
    assert hass.states.get(DELAY)
    assert er.async_get(hass).async_get(DISTANCE) is None
    assert mower.commands.count(0x54) == 3
