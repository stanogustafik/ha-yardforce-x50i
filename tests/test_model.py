from datetime import date, datetime, time

import pytest

from custom_components.zapny_yardforce.mowap import (
    Activity,
    Command,
    ErrorCode,
    FaultRecord,
    Frame,
    MowerData,
    StateCode,
    TimeInterval,
    WorkMode,
)
from custom_components.zapny_yardforce.mowap.const import STATE_ACTIVITY
from custom_components.zapny_yardforce.mowap.model import (
    decode_cut_days,
    encode_cut_days,
    encode_schedule_interval,
)


def parse(command: int, data: str) -> MowerData:
    result = MowerData()
    assert result.apply(Frame(0, command, bytes.fromhex(data)))
    return result


@pytest.mark.parametrize("command", [Command.GET_STATE, Command.NOTIFY_STATE])
def test_state(command: Command) -> None:
    data = parse(command, "0B")
    assert data.state is StateCode.CHARGING
    assert data.activity is Activity.DOCKED


def test_every_state_has_an_activity() -> None:
    assert set(STATE_ACTIVITY) == set(StateCode)


def test_activities_match_home_assistant() -> None:
    # Values of homeassistant.components.lawn_mower.LawnMowerActivity.
    assert set(Activity) == {"error", "paused", "mowing", "docked", "returning"}


def test_unknown_state_keeps_the_code() -> None:
    data = parse(Command.NOTIFY_STATE, "63")
    assert (data.state_code, data.state, data.activity) == (0x63, None, None)


def test_error_codes_are_not_bcd() -> None:
    assert parse(Command.NOTIFY_ERROR, "0A").error is ErrorCode.ERROR1
    assert parse(Command.NOTIFY_ERROR, "1C").error is ErrorCode.ERROR20R


def test_work_mode() -> None:
    assert parse(Command.GET_WORK_MODE, "03").work_mode is WorkMode.CHARGE
    assert parse(Command.NOTIFY_WORK_MODE, "0100").work_mode is WorkMode.RUN


def test_battery() -> None:
    # Payload captured from an MB400 by cloudhawk-mower.
    data = parse(Command.GET_BATTERY, "0100CE640004")
    assert data.battery_level == 100
    assert data.charging is True
    assert data.battery_voltage == 20.6
    assert data.charging_current == 0


def test_settings() -> None:
    assert parse(Command.GET_RAIN_SENSOR, "01").rain_sensor is True
    assert parse(Command.GET_RAIN_SENSOR, "02").rain_sensor is False
    assert parse(Command.GET_RAIN_DELAY, "0168").rain_delay_minutes == 360
    assert parse(Command.GET_ULTRASONIC, "00").ultrasonic is False
    assert parse(Command.GET_DATE, "07EA0C1A").mower_date == date(2026, 12, 26)
    assert parse(Command.GET_TIME, "141A").mower_time == time(20, 26)
    assert parse(Command.GET_FIRMWARE, "56312E3000").firmware == "V1.0"


def test_schedule() -> None:
    schedule = parse(Command.GET_SCHEDULE, "0800091E0A000B0000000000").schedule
    assert schedule == (
        TimeInterval(time(8), time(9, 30)),
        TimeInterval(time(10), time(11)),
        TimeInterval(time(0), time(0)),
    )
    assert encode_schedule_interval(2, schedule[0]) == bytes.fromhex("020800091E")


def test_schedule_validation() -> None:
    with pytest.raises(ValueError):
        encode_schedule_interval(3, TimeInterval(time(8), time(9)))
    with pytest.raises(ValueError):
        encode_schedule_interval(0, TimeInterval(time(9), time(9)))


def test_cut_days_start_on_sunday() -> None:
    assert decode_cut_days(0b0000001) == {6}
    assert decode_cut_days(0b0000010) == {0}
    assert encode_cut_days([6, 0]) == b"\x03"
    for mask in range(128):
        assert encode_cut_days(decode_cut_days(mask)) == bytes([mask])
    with pytest.raises(ValueError):
        encode_cut_days([7])


def test_history() -> None:
    health = parse(Command.GET_HEALTH, "00A5130092")
    assert (health.work_minutes, health.charge_cycles) == (165 * 60 + 19, 146)
    faults = parse(Command.GET_FAULTS, "07EA0C1A141A12" + "00" * 21).faults
    assert faults == (FaultRecord(datetime(2026, 12, 26, 20, 26), 18),)


def test_capabilities() -> None:
    capabilities = parse(Command.NOTIFY_CAPABILITIES, "011801").capabilities
    assert capabilities
    assert capabilities.language and capabilities.ultrasonic
    assert capabilities.rain_sensor and capabilities.multi_area
    assert not capabilities.cut_width and not capabilities.led


@pytest.mark.parametrize(
    ("group", "command", "data"),
    [
        (0x00, Command.GET_STATE, ""),  # no value
        (0x00, Command.GET_BATTERY, "0000CEFF0000"),  # 255 %
        (0x00, Command.GET_DATE, "07EA0D01"),  # month 13
        (0x00, Command.GET_SCHEDULE, "FF" * 12),
        (0x00, Command.START, ""),
        (0x00, 0x03, "00000000"),  # PIN is never stored
        (0x20, Command.GET_STATE, "01"),
    ],
)
def test_unusable_frames_change_nothing(group: int, command: int, data: str) -> None:
    result = MowerData()
    assert not result.apply(Frame(group, command, bytes.fromhex(data)))
    assert result == MowerData()
