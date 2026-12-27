"""The schedule, driven minute by minute against the simulated mower."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
import voluptuous as vol

from custom_components.yardforce_x50i.mowap import StateCode
from custom_components.yardforce_x50i.schedule import (
    DAYS_SCHEMA,
    Interval,
    MowingSchedule,
    ScheduleData,
    schedule_store,
)

from .conftest import value, wait_until
from .simulator import SimulatedMower

MOWER = "lawn_mower.yard_force_x50i"
CALENDAR = "calendar.yard_force_x50i_mowing_schedule"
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
def run_to(entry: MockConfigEntry, clock: Clock) -> RunTo:
    """Let time pass, with one poll and one tick each minute.

    Home Assistant's timers are not used, because moving them would also expire the
    timeouts of the connection.
    """

    async def run(until: str) -> None:
        while clock.now < local(until):
            clock.now += timedelta(minutes=1)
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


async def test_calendar(
    hass: HomeAssistant, schedule: MowingSchedule, run_to: RunTo
) -> None:
    await schedule.async_set_days(
        DAYS_SCHEMA(days(("09:00", "09:10"), ("23:00", "23:30")))
    )

    async def events(start: str, end: str) -> list[str]:
        answer = await hass.services.async_call(
            "calendar",
            "get_events",
            {"entity_id": CALENDAR, "start_date_time": start, "end_date_time": end},
            blocking=True,
            return_response=True,
        )
        return [event["start"] for event in answer[CALENDAR]["events"]]

    assert await events("2026-05-04T09:05:00+02:00", "2026-05-11T09:01:00+02:00") == [
        "2026-05-04T09:00:00+02:00",  # still running
        "2026-05-04T23:00:00+02:00",
        "2026-05-11T09:00:00+02:00",
    ]
    assert value(hass, CALENDAR) == "off"
    await run_to("09:00")
    await wait_until(lambda: value(hass, CALENDAR) == "on")
    await run_to("09:10")
    await wait_until(lambda: value(hass, CALENDAR) == "off")
    assert hass.states.get(CALENDAR).attributes["start_time"] == "2026-05-04 23:00:00"

    await schedule.async_set_enabled(False)
    assert await events("2026-05-04T00:00:00+02:00", "2026-05-12T00:00:00+02:00") == []


async def test_calendar_when_the_clocks_change(schedule: MowingSchedule) -> None:
    sunday = [[], [], [], [], [], [], [{"start": "02:30", "end": "04:00"}]]
    await schedule.async_set_days(DAYS_SCHEMA(sunday))
    for month, day in ((3, 29), (10, 25)):
        begin = datetime(2026, month, day, tzinfo=ZONE)
        planned = list(schedule.planned(begin, begin + timedelta(days=1)))
        assert [f"{s:%H:%M}-{e:%H:%M}" for s, e in planned] == ["02:30-04:00"]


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
        await client.send_json_auto_id({"type": f"yardforce_x50i/{command}", **data})
        return await client.receive_json()

    listed = (await call("schedules"))["result"]
    assert [item["entry_id"] for item in listed] == [entry.entry_id]
    assert listed[0]["enabled"] is False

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
    assert (await call("schedules"))["error"]["code"] == "unauthorized"


async def test_panel_is_served_and_removed(
    hass: HomeAssistant, entry: MockConfigEntry, hass_client: Any
) -> None:
    panel = hass.data["frontend_panels"]["yardforce-x50i"]
    url = panel.config["_panel_custom"]["module_url"]
    response = await (await hass_client()).get(url)
    assert response.status == 200
    assert "customElements.define" in await response.text()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert "yardforce-x50i" not in hass.data["frontend_panels"]
