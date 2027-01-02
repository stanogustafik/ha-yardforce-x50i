"""The mower's working hours, which follow the schedule day by day."""

from datetime import timedelta

from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.zapny_yardforce.mowap import StateCode
from custom_components.zapny_yardforce.schedule import (
    DAYS_SCHEMA,
    MowingSchedule,
    ScheduleData,
)

from .simulator import SimulatedMower
from .test_schedule import (
    DOCK,
    MOWER,
    START,
    Clock,
    RunTo,
    clock,  # noqa: F401
    days,
    local,
    rainy,  # noqa: F401
    run_to,  # noqa: F401
    schedule,  # noqa: F401
    sent,
)

# ruff: noqa: F811

NO_DAYS, MONDAY, TUESDAY = b"\x00", b"\x02", b"\x04"
OWN_TIMES = bytes.fromhex("080009000A000B0000000000")
PLANNED = bytes((9, 0, 9, 10)) * 3


@pytest.fixture(autouse=True)
def no_own_days(mower: SimulatedMower) -> None:
    """All mowing days are off in the app, as the panel used to advise."""
    mower.values[0x11] = NO_DAYS


async def command(hass: HomeAssistant, service: str) -> None:
    await hass.services.async_call(
        "lawn_mower", service, {"entity_id": MOWER}, blocking=True
    )


async def test_times_of_the_day_are_written_before_the_start(
    schedule: MowingSchedule, mower: SimulatedMower, run_to: RunTo
) -> None:
    await run_to("08:59")
    assert mower.values[0x11] == MONDAY
    assert mower.values[0x13] == PLANNED
    assert mower.values[0x19] == bytes.fromhex("07EA0504")
    mower.received.clear()
    await run_to("09:01")
    assert mower.state == StateCode.CUTTING
    await run_to("09:12")
    assert sent(mower) == [START, DOCK]
    assert not {0x12, 0x14} & set(mower.commands)  # written once a day


async def test_next_day(
    schedule: MowingSchedule, mower: SimulatedMower, run_to: RunTo, clock: Clock
) -> None:
    plan = days()
    plan[0] = [{"start": "07:00", "end": "11:00"}, {"start": "17:00", "end": "21:00"}]
    plan[1] = [{"start": "13:00", "end": "21:00"}]
    await schedule.async_set_days(DAYS_SCHEMA(plan))
    await run_to("08:59")
    assert mower.values[0x13] == bytes((7, 0, 11, 0)) + bytes((17, 0, 21, 0)) * 2
    mower.silent_commands = set(range(256))  # unreachable at midnight
    clock.now = local("00:00") + timedelta(days=1)
    await schedule.async_tick(clock.now)
    assert mower.values[0x11] == MONDAY
    mower.silent_commands = set()
    clock.now += timedelta(hours=6)
    await schedule._coordinator.async_refresh()
    await schedule.async_tick(clock.now)
    assert mower.values[0x11] == TUESDAY
    assert mower.values[0x13] == bytes((13, 0, 21, 0)) * 3
    clock.now += timedelta(days=1)
    await schedule.async_tick(clock.now)
    assert mower.values[0x11] == NO_DAYS


async def test_time_added_while_it_is_running(
    schedule: MowingSchedule, mower: SimulatedMower, run_to: RunTo
) -> None:
    await run_to("09:20")
    mower.set_state(StateCode.CHARGING)
    mower.received.clear()
    await schedule.async_set_days(
        DAYS_SCHEMA(days(("09:00", "09:10"), ("09:15", "09:40")))
    )
    await run_to("09:21")
    assert mower.state == StateCode.CUTTING
    await run_to("09:45")
    assert sent(mower) == [START, DOCK]


async def test_turning_the_schedule_off_restores_the_own_hours(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    schedule: MowingSchedule,
    mower: SimulatedMower,
    run_to: RunTo,
) -> None:
    await run_to("09:02")
    await schedule.async_set_enabled(False)
    await run_to("09:05")
    assert mower.values[0x11] == MONDAY  # the run still ends on time
    assert await hass.config_entries.async_reload(entry.entry_id)
    await run_to("09:12")
    assert sent(mower) == [START, DOCK]
    assert mower.values[0x11] == NO_DAYS
    assert mower.values[0x13] == OWN_TIMES


async def test_start_by_hand(
    hass: HomeAssistant, entry: MockConfigEntry, mower: SimulatedMower, run_to: RunTo
) -> None:
    await command(hass, "start_mowing")
    assert mower.state == StateCode.CUTTING
    assert mower.values[0x13] == bytes((8, 58, 11, 58)) * 3
    mower.silent_commands = {0x12}
    await command(hass, "dock")
    mower.silent_commands = set()
    await run_to("09:05")  # the failure is made up for
    assert mower.values[0x11] == NO_DAYS
    assert mower.values[0x13] == OWN_TIMES

    await command(hass, "start_mowing")
    mower.values[0x11] = b"\x7f"  # changed in the app
    await run_to("12:06")
    assert mower.values[0x11] == b"\x7f"


async def test_start_by_hand_within_the_own_hours(
    hass: HomeAssistant, entry: MockConfigEntry, mower: SimulatedMower
) -> None:
    mower.values[0x11] = MONDAY
    await command(hass, "start_mowing")  # 8:58, allowed from 8 to 9
    assert mower.state == StateCode.CUTTING
    assert not {0x12, 0x14} & set(mower.commands)


async def test_sent_home_by_hand_stays_home(
    hass: HomeAssistant,
    schedule: MowingSchedule,
    mower: SimulatedMower,
    run_to: RunTo,
) -> None:
    await schedule.async_set_days(
        DAYS_SCHEMA(days(("09:00", "10:00"), ("17:00", "18:00")))
    )
    await run_to("09:10")
    await command(hass, "dock")
    assert mower.values[0x11] == MONDAY
    assert mower.values[0x13] == bytes((17, 0, 18, 0)) * 3
    await command(hass, "start_mowing")
    assert mower.state == StateCode.CUTTING


async def test_no_hours_in_the_rain(
    mower: SimulatedMower, run_to: RunTo, rainy
) -> None:
    await run_to("09:10")
    assert mower.values[0x11] == MONDAY
    await rainy("on")
    await run_to("09:12")
    assert mower.values[0x11] == NO_DAYS
    mower.set_state(StateCode.CHARGING)
    await rainy("off")
    await run_to("09:40")
    assert mower.values[0x11] == MONDAY
    assert mower.state == StateCode.CUTTING


async def test_no_hours_for_a_skipped_time(
    schedule: MowingSchedule, mower: SimulatedMower, run_to: RunTo
) -> None:
    await schedule.async_set_skip(True)
    await run_to("09:05")
    assert mower.values[0x11] == NO_DAYS


async def test_follows_a_run_that_the_mower_began(
    schedule: MowingSchedule, mower: SimulatedMower, run_to: RunTo
) -> None:
    mower.silent_commands = set(range(256))
    await run_to("09:07")
    mower.silent_commands = set()
    mower.received.clear()
    mower.state = StateCode.CUTTING
    await run_to("09:12")
    assert sent(mower) == [DOCK]


async def test_more_times_than_the_mower_can_hold(
    schedule: MowingSchedule, mower: SimulatedMower, run_to: RunTo
) -> None:
    times = [(f"{hour:02}:00", f"{hour:02}:10") for hour in (9, 11, 13, 15)]
    await schedule.async_set_days(DAYS_SCHEMA(days(*times)))
    await run_to("08:59")
    assert mower.values[0x13] == bytes((9, 0, 9, 10, 11, 0, 11, 10, 13, 0, 13, 10))
    await run_to("09:11")
    assert mower.values[0x13] == bytes((11, 0, 11, 10, 13, 0, 13, 10, 15, 0, 15, 10))


@pytest.mark.parametrize("silent", [{0x13}, {0x1A, 0x1C}])
async def test_starts_even_if_something_is_unsupported(
    hass: HomeAssistant, entry: MockConfigEntry, mower: SimulatedMower, silent: set[int]
) -> None:
    mower.silent_commands = silent
    await command(hass, "start_mowing")
    assert sent(mower) == [START]


async def test_run_until_midnight(
    hass: HomeAssistant, entry: MockConfigEntry, mower: SimulatedMower, clock: Clock
) -> None:
    clock.now = local("23:10")
    await command(hass, "start_mowing")
    assert mower.values[0x13] == bytes((23, 10, 23, 59)) * 3
    stored = entry.runtime_data.schedule._data
    assert ScheduleData.from_dict(stored.as_dict()) == stored


async def test_refusal_is_explained_and_repaired(
    hass: HomeAssistant,
    schedule: MowingSchedule,
    mower: SimulatedMower,
    run_to: RunTo,
    caplog: pytest.LogCaptureFixture,
) -> None:
    await run_to("08:59")
    mower.values[0x11] = NO_DAYS  # somebody turned the days off in the app
    await run_to("09:03")
    assert "The mower refused to start" in caplog.text
    assert mower.values[0x11] == MONDAY
