"""The schedule, driven minute by minute against the simulated mower."""

from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
import voluptuous as vol

from custom_components.zapny_yardforce.mowap import StateCode
from custom_components.zapny_yardforce.rain import RainWatch
from custom_components.zapny_yardforce.schedule import (
    DAYS_SCHEMA,
    Interval,
    MowingSchedule,
    ScheduleData,
    schedule_store,
)

from .conftest import value, wait_until
from .simulator import SimulatedMower

MOWER = "lawn_mower.yard_force_x50i"
SWITCH = "switch.yard_force_x50i_mowing_schedule"
NEXT = "sensor.yard_force_x50i_next_scheduled_mowing"

ZONE = dt_util.get_time_zone("Europe/Bratislava")

START, DOCK = 0x05, 0x06

type RunTo = Callable[[str], Awaitable[None]]


def days(*monday: tuple[str, str]) -> list[list[dict[str, str]]]:
    return [[{"start": start, "end": end} for start, end in monday]] + [[]] * 6


@dataclass
class Clock:
    now: datetime


@pytest.fixture(autouse=True)
async def clock(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch) -> Clock:
    """A clock that starts on a Monday and moves only when told to."""
    await hass.config.async_set_time_zone("Europe/Bratislava")
    clock = Clock(local("08:58"))
    monkeypatch.setattr(dt_util, "now", lambda time_zone=None: clock.now)
    # A real minute starting during a test would bring in the real date.
    monkeypatch.setattr(MowingSchedule, "async_run", lambda self: lambda: None)
    return clock


def local(clock: str) -> datetime:
    at = time.fromisoformat(clock)
    return datetime(
        2026,
        5,
        4,
        at.hour,
        at.minute,
        tzinfo=dt_util.get_time_zone("Europe/Bratislava"),
    )


@pytest.fixture
def run_to(entry: MockConfigEntry, clock: Clock, mower: SimulatedMower) -> RunTo:
    """Let time pass, with one poll and one tick each minute.

    Home Assistant's timers are not used, because moving them would also expire the
    timeouts of the connection.
    """

    async def run(until: str) -> None:
        while clock.now < local(until):
            clock.now += timedelta(minutes=1)
            mower.advance_clock()
            await entry.runtime_data.coordinator.async_refresh()
            await entry.runtime_data.schedule.async_tick(clock.now)

    return run


@pytest.fixture
async def schedule(entry: MockConfigEntry) -> MowingSchedule:
    planned = entry.runtime_data.schedule
    await planned.async_set_days(DAYS_SCHEMA(days(("09:00", "09:10"))))
    await planned.async_set_enabled(True)
    return planned


def sent(mower: SimulatedMower) -> list[int]:
    return [command for command in mower.commands if command in (START, DOCK)]


async def test_starts_and_docks(
    schedule: MowingSchedule, mower: SimulatedMower, run_to: RunTo
) -> None:
    await run_to("08:59")
    assert sent(mower) == []
    await run_to("09:09")
    assert sent(mower) == [START]
    assert schedule.as_dict()["last_outcome"] == "started"
    await run_to("09:20")
    assert sent(mower) == [START, DOCK]


async def test_is_off_until_turned_on(
    entry: MockConfigEntry, mower: SimulatedMower, run_to: RunTo
) -> None:
    await entry.runtime_data.schedule.async_set_days(
        DAYS_SCHEMA(days(("09:00", "09:10")))
    )
    await run_to("09:12")
    assert sent(mower) == []


async def test_turning_off_still_docks(
    schedule: MowingSchedule, mower: SimulatedMower, run_to: RunTo
) -> None:
    await run_to("09:02")
    await schedule.async_set_enabled(False)
    await run_to("09:12")
    assert sent(mower) == [START, DOCK]


@pytest.mark.parametrize("state", [StateCode.LIFTED, StateCode.TURNED_OVER])
async def test_never_starts_after_a_fault(
    schedule: MowingSchedule, mower: SimulatedMower, run_to: RunTo, state: StateCode
) -> None:
    mower.state = state
    await run_to("09:00")
    mower.set_state(StateCode.STANDBY)
    await run_to("09:12")
    assert sent(mower) == []
    assert schedule.as_dict()["last_outcome"] == "mower_error"


async def test_short_outage_only_delays_the_start(
    schedule: MowingSchedule, mower: SimulatedMower, run_to: RunTo
) -> None:
    mower.silent_commands = set(range(256))
    await run_to("09:02")
    mower.silent_commands = set()
    await run_to("09:05")
    assert sent(mower)[-1:] == [START]
    assert schedule.as_dict()["last_outcome"] == "started"


async def test_mower_switched_on_later_does_not_start(
    schedule: MowingSchedule, mower: SimulatedMower, run_to: RunTo
) -> None:
    mower.silent_commands = set(range(256))
    await run_to("09:06")
    mower.silent_commands = set()
    mower.received.clear()
    await run_to("09:12")
    assert sent(mower) == []
    assert schedule.as_dict()["last_outcome"] == "no_contact"


async def test_lost_reply_does_not_start_twice(
    schedule: MowingSchedule, mower: SimulatedMower, run_to: RunTo
) -> None:
    await run_to("08:59")
    mower.silent_commands = {START}
    await run_to("09:00")
    mower.set_state(StateCode.CUTTING)  # it did start, only the reply was lost
    await run_to("09:12")
    assert sent(mower) == [START, DOCK]


async def test_return_waits_for_the_connection(
    schedule: MowingSchedule, mower: SimulatedMower, run_to: RunTo
) -> None:
    await run_to("09:05")
    mower.silent_commands = set(range(256))
    await run_to("09:15")
    mower.silent_commands = set()
    mower.received.clear()
    await run_to("09:18")
    assert sent(mower) == [DOCK]


async def test_manual_run_is_left_alone(
    schedule: MowingSchedule, mower: SimulatedMower, run_to: RunTo
) -> None:
    await run_to("09:12")
    mower.received.clear()
    mower.set_state(StateCode.CUTTING)
    await run_to("09:30")
    assert sent(mower) == []


async def test_restart_docks_but_never_starts(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    schedule: MowingSchedule,
    mower: SimulatedMower,
    run_to: RunTo,
    clock: Clock,
) -> None:
    await run_to("09:01")
    assert await hass.config_entries.async_unload(entry.entry_id)
    clock.now = local("09:11")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await run_to("09:12")
    assert sent(mower) == [START, DOCK]

    mower.received.clear()
    mower.state = StateCode.CHARGING
    restarted = entry.runtime_data.schedule
    await restarted.async_set_days(DAYS_SCHEMA(days(("09:15", "10:00"))))
    assert await hass.config_entries.async_unload(entry.entry_id)
    clock.now = local("09:16")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await run_to("09:20")
    assert sent(mower) == []


RAIN = "binary_sensor.rain"


@pytest.fixture
async def rainy(
    hass: HomeAssistant, entry: MockConfigEntry, schedule: MowingSchedule
) -> AsyncIterator[Callable[[str], Awaitable[None]]]:
    """Follow a rain sensor with a drying time of 20 minutes, from 9 to 11."""
    options = {"rain_sensor": RAIN, "weather": "weather.home", "drying_time": 20}
    hass.config_entries.async_update_entry(entry, options=options)
    assert await hass.config_entries.async_reload(entry.entry_id)
    planned = entry.runtime_data.schedule
    await planned.async_set_days(DAYS_SCHEMA(days(("09:00", "11:00"))))
    stop = planned._rain.async_run(planned._rain_changed)

    async def rain(state: str) -> None:
        hass.states.async_set(RAIN, state)
        await hass.async_block_till_done()

    yield rain
    stop()


async def test_rain_postpones_the_start(
    entry: MockConfigEntry, mower: SimulatedMower, run_to: RunTo, rainy: Any
) -> None:
    await rainy("on")
    await run_to("09:30")
    assert entry.runtime_data.schedule.as_dict()["raining"]
    await rainy("off")
    assert entry.runtime_data.schedule.as_dict()["dry_at"] == (
        "2026-05-04T09:50:00+02:00"
    )
    await run_to("09:49")
    assert sent(mower) == []
    await run_to("09:50")
    assert sent(mower) == [START]
    await run_to("11:05")
    assert sent(mower) == [START, DOCK]


async def test_rain_interrupts_mowing(
    mower: SimulatedMower, run_to: RunTo, rainy: Any
) -> None:
    await run_to("09:10")
    await rainy("on")
    await run_to("09:12")
    assert sent(mower) == [START, DOCK]
    mower.set_state(StateCode.CHARGING)
    await rainy("unavailable")
    await run_to("09:40")
    assert sent(mower) == [START, DOCK, START]


async def test_rain_until_the_end(
    entry: MockConfigEntry, mower: SimulatedMower, run_to: RunTo, rainy: Any
) -> None:
    await rainy("on")
    await run_to("10:30")
    await rainy("off")
    await run_to("11:05")
    assert sent(mower) == []
    assert entry.runtime_data.schedule.as_dict()["last_outcome"] == "rain"


async def test_start_by_hand_in_the_rain(
    hass: HomeAssistant, mower: SimulatedMower, run_to: RunTo, rainy: Any
) -> None:
    await run_to("09:10")
    mower.set_state(StateCode.CHARGING)
    await rainy("on")
    await run_to("09:12")
    await hass.services.async_call(
        "lawn_mower", "start_mowing", {"entity_id": MOWER}, blocking=True
    )
    await run_to("09:30")
    assert sent(mower) == [START, START]


async def test_changed_times_during_rain(
    entry: MockConfigEntry, mower: SimulatedMower, run_to: RunTo, rainy: Any
) -> None:
    await rainy("on")
    await run_to("09:05")
    await rainy("off")
    await entry.runtime_data.schedule.async_set_days(
        DAYS_SCHEMA(days(("09:30", "09:50")))
    )
    await run_to("09:28")
    assert sent(mower) == []
    await run_to("09:55")
    assert sent(mower) == [START, DOCK]


async def test_rain_is_remembered_after_a_restart(
    hass: HomeAssistant, entry: MockConfigEntry, run_to: RunTo, rainy: Any
) -> None:
    await rainy("on")
    await rainy("off")
    await entry.runtime_data.schedule._async_save()
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert entry.runtime_data.schedule.as_dict()["dry_at"]


SKIP = "switch.yard_force_x50i_skip_next_mowing"


async def test_skips_only_the_next_start(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    schedule: MowingSchedule,
    mower: SimulatedMower,
    run_to: RunTo,
) -> None:
    await schedule.async_set_days(
        DAYS_SCHEMA(days(("09:00", "09:10"), ("09:20", "09:30")))
    )
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": SKIP}, blocking=True
    )
    assert value(hass, SKIP) == "on"
    status = schedule.as_dict()
    assert status["skipped"] == "2026-05-04T09:00:00+02:00"
    assert status["next_start"] == "2026-05-04T09:20:00+02:00"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await run_to("09:19")
    assert sent(mower) == []
    assert value(hass, SKIP) == "off"
    status = entry.runtime_data.schedule.as_dict()
    assert status["last_outcome"] == "skipped"
    assert status["last_time"] == "2026-05-04T09:00:00+02:00"
    await run_to("09:21")
    assert sent(mower) == [START]


async def test_skipping_can_be_taken_back(
    schedule: MowingSchedule, mower: SimulatedMower, run_to: RunTo
) -> None:
    await schedule.async_set_skip(True)
    assert schedule.as_dict()["next_start"] == "2026-05-11T09:00:00+02:00"
    await schedule.async_set_skip(False)
    await run_to("09:01")
    assert sent(mower) == [START]


async def test_skip_follows_the_schedule(
    entry: MockConfigEntry, schedule: MowingSchedule
) -> None:
    await schedule.async_set_skip(True)
    await schedule.async_set_days(DAYS_SCHEMA(days(("09:00", "09:30"))))
    assert schedule.skipped
    await schedule.async_set_days(DAYS_SCHEMA(days(("09:05", "09:30"))))
    assert schedule.skipped is None
    await schedule.async_set_skip(True)
    await schedule.async_set_enabled(False)
    assert schedule.skipped is None
    with pytest.raises(ServiceValidationError):
        await schedule.async_set_skip(True)


async def test_skip_while_waiting_for_dry_grass(
    entry: MockConfigEntry, mower: SimulatedMower, run_to: RunTo, rainy: Any
) -> None:
    planned = entry.runtime_data.schedule
    await rainy("on")
    await run_to("09:05")
    status = planned.as_dict()
    assert status["waiting_since"] == "2026-05-04T09:00:00+02:00"
    assert status["waiting_outlook"] == "raining"
    await planned.async_set_skip(True)
    assert planned.as_dict()["skipped"] == "2026-05-04T09:00:00+02:00"
    await rainy("off")
    assert planned.as_dict()["waiting_outlook"] == "drying"
    await run_to("09:40")
    assert sent(mower) == []
    assert planned.as_dict()["last_outcome"] == "skipped"
    assert planned.skipped is None


async def test_outlook(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    mower: SimulatedMower,
    run_to: RunTo,
    rainy: Any,
) -> None:
    planned = entry.runtime_data.schedule

    def outlook() -> str:
        return planned.as_dict()["next_outlook"]

    assert outlook() == "ready"
    await rainy("on")
    assert outlook() == "raining"
    await rainy("off")
    assert outlook() == "drying"
    await planned.async_set_days(DAYS_SCHEMA(days(("09:00", "09:30"))))
    assert outlook() == "too_wet"
    mower.set_state(StateCode.LIFTED)
    await run_to("08:59")
    assert outlook() == "mower_error"
    mower.silent_commands = set(range(256))
    await entry.runtime_data.coordinator.async_refresh()
    assert outlook() == "no_contact"


async def test_rain_is_shown_while_the_schedule_is_off(
    hass: HomeAssistant, entry: MockConfigEntry, rainy: Any
) -> None:
    sensor = "sensor.yard_force_x50i_rain"
    planned = entry.runtime_data.schedule
    await planned.async_set_enabled(False)
    assert value(hass, sensor) == "unknown"
    await rainy("off")
    assert value(hass, sensor) == "dry"
    assert planned.as_dict()["rain"] == {
        "state": "dry",
        "sources": [
            {"entity_id": RAIN, "state": "off", "available": True},
            {"entity_id": "weather.home", "state": None, "available": False},
        ],
    }
    await rainy("on")
    assert value(hass, sensor) == "raining"
    await rainy("unavailable")
    assert value(hass, sensor) == "drying"
    assert planned.as_dict()["rain"]["sources"][0]["available"] is False


TOTAL = {"state_class": "total_increasing"}


@pytest.mark.parametrize(
    ("entity_id", "states", "attributes", "raining", "wet"),
    [
        ("weather.home", ["sunny", "pouring"], {}, True, True),
        ("weather.home", ["rainy", "cloudy"], {}, False, True),
        ("weather.home", ["cloudy", "lightning"], {}, False, False),
        ("sensor.rain", ["0", "0.4"], {"state_class": "measurement"}, True, True),
        ("sensor.rain", ["5.2", "5.4"], TOTAL, False, True),
        ("sensor.rain", ["5.2", "0"], TOTAL, False, False),
        ("sensor.rain", ["unavailable", "5.2"], TOTAL, False, False),
        ("sensor.rain", ["0", "unknown"], {}, False, False),
    ],
)
async def test_what_counts_as_rain(
    hass: HomeAssistant,
    entity_id: str,
    states: list[str],
    attributes: dict[str, str],
    raining: bool,
    wet: bool,
) -> None:
    key = "weather" if entity_id.startswith("weather") else "rain_sensor"
    watch = RainWatch(hass, {key: entity_id, "drying_time": 60})
    hass.states.async_set(entity_id, states[0], attributes)
    stop = watch.async_run(lambda: None)
    hass.states.async_set(entity_id, states[1], attributes)
    await hass.async_block_till_done()
    stop()
    assert (watch.raining, watch.wet) == (raining, wet)


async def test_switch_and_next_start(
    hass: HomeAssistant, schedule: MowingSchedule, run_to: RunTo
) -> None:
    assert value(hass, SWITCH) == "on"
    assert value(hass, NEXT) == "2026-05-04T07:00:00+00:00"
    await run_to("09:00")
    await wait_until(lambda: value(hass, NEXT) == "2026-05-11T07:00:00+00:00")
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": SWITCH}, blocking=True
    )
    assert value(hass, SWITCH) == "off"
    assert value(hass, NEXT) == "unknown"


async def test_schedule_is_deleted_with_the_mower(
    hass: HomeAssistant, entry: MockConfigEntry, schedule: MowingSchedule
) -> None:
    assert await schedule_store(hass, entry.entry_id).async_load()
    await hass.config_entries.async_remove(entry.entry_id)
    assert await schedule_store(hass, entry.entry_id).async_load() is None


def test_touching_intervals_are_joined() -> None:
    result = DAYS_SCHEMA(
        days(("10:00", "12:00"), ("08:00", "10:00"), ("13:00", "14:00"))
    )
    assert result[0] == (
        Interval(time(8), time(12)),
        Interval(time(13), time(14)),
    )


@pytest.mark.parametrize(
    "invalid",
    [
        days(("10:00", "10:00")),
        days(("12:00", "10:00")),
        days(("", "10:00")),
        days(("24:00", "25:00")),
        [[]] * 6,
        [[{"start": "10:00"}]] + [[]] * 6,
    ],
)
def test_invalid_days(invalid: Any) -> None:
    with pytest.raises(vol.Invalid):
        DAYS_SCHEMA(invalid)


def test_storage_round_trip() -> None:
    data = ScheduleData(
        True, DAYS_SCHEMA(days(("08:00", "10:00"))), local("10:00"), local("08:00")
    )
    assert ScheduleData.from_dict(data.as_dict()) == data


async def test_panel_commands(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    mower: SimulatedMower,
    hass_ws_client: Any,
    hass_read_only_access_token: str,
) -> None:
    client = await hass_ws_client(hass)

    async def call(command: str, **data: Any) -> dict[str, Any]:
        await client.send_json_auto_id({"type": f"zapny_yardforce/{command}", **data})
        return await client.receive_json()

    plan = days(("09:00", "11:00"))
    saved = await call(
        "schedule/save", entry_id=entry.entry_id, days=plan, enabled=True
    )
    assert saved["result"]["days"] == plan
    assert saved["result"]["next_start"] == "2026-05-04T09:00:00+02:00"
    bad = await call("schedule/save", entry_id=entry.entry_id, days=days(("9", "8")))
    assert not bad["success"]
    assert (await call("schedule/save", entry_id="other"))["error"]["code"] == (
        "not_found"
    )

    own = await call("mower_schedule", entry_id=entry.entry_id)
    assert own["result"] == {
        "days": [0],
        "intervals": [
            {"start": "08:00", "end": "09:00"},
            {"start": "10:00", "end": "11:00"},
        ],
    }
    mower.silent_commands = {0x13}
    assert (await call("mower_schedule", entry_id=entry.entry_id))["result"] is None

    client = await hass_ws_client(hass, hass_read_only_access_token)
    denied = await call("schedule/save", entry_id=entry.entry_id, enabled=False)
    assert denied["error"]["code"] == "unauthorized"


async def test_schedules_are_sent_after_every_change(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    hass_ws_client: Any,
    hass_read_only_access_token: str,
) -> None:
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id({"type": "zapny_yardforce/schedules"})
    subscription = await client.receive_json()
    assert subscription["success"]

    async def received() -> list[dict[str, Any]]:
        return (await client.receive_json())["event"]

    (mower,) = await received()
    assert mower["entry_id"] == entry.entry_id
    assert mower["enabled"] is False
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": SWITCH}, blocking=True
    )
    assert (await received())[0]["enabled"] is True
    plan = days(("09:00", "11:00"))
    await entry.runtime_data.schedule.async_set_days(DAYS_SCHEMA(plan))
    assert (await received())[0]["days"] == plan

    assert await hass.config_entries.async_unload(entry.entry_id)
    while await received():
        pass
    await client.send_json_auto_id(
        {"type": "unsubscribe_events", "subscription": subscription["id"]}
    )
    while (answer := await client.receive_json())["type"] == "event":
        assert answer["event"] == []
    assert answer["success"]


async def test_panel_is_served_and_removed(
    hass: HomeAssistant, entry: MockConfigEntry, hass_client: Any
) -> None:
    panel = hass.data["frontend_panels"]["zapny-yardforce"]
    url = panel.config["_panel_custom"]["module_url"]
    response = await (await hass_client()).get(url)
    assert response.status == 200
    script = await response.text()
    assert '"zapny-yardforce-panel"' in script
    assert '"zapny-yardforce-schedule-card"' in script
    assert url in hass.data["frontend_extra_module_url"].urls  # for the card
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert "zapny-yardforce" not in hass.data["frontend_panels"]
