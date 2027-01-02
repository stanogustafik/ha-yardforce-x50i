"""Mower data and the parsers that fill it.

Partly adapted from cloudhawk-mower, see THIRD_PARTY_NOTICES.md.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime, time

from .const import (
    STATE_ACTIVITY,
    Activity,
    Command,
    ErrorCode,
    Group,
    StateCode,
    WorkMode,
)
from .frame import Frame

SCHEDULE_INTERVALS = 3


@dataclass(frozen=True, slots=True)
class TimeInterval:
    """One mowing interval. It applies to every enabled mowing day.

    An unused interval is assumed to be 00:00 to 00:00, see `EMPTY_INTERVAL`.
    """

    start: time
    end: time


EMPTY_INTERVAL = TimeInterval(time(0), time(0))


@dataclass(frozen=True, slots=True)
class FaultRecord:
    """One entry of the fault history, in the mower's local time."""

    timestamp: datetime
    code: int


@dataclass(frozen=True, slots=True)
class Capabilities:
    """Features the app shows or hides for this mower."""

    language: bool
    ultrasonic: bool
    rain_sensor: bool
    cut_width: bool
    multi_area: bool
    led: bool


@dataclass(slots=True)
class MowerData:
    """Last known values. None means the mower has not reported the value yet."""

    state_code: int | None = None
    error_code: int | None = None
    work_mode_code: int | None = None

    battery_level: int | None = None
    # The app reads only the level. The other three follow cloudhawk-mower.
    charging: bool | None = None
    battery_voltage: float | None = None
    charging_current: float | None = None

    firmware: str | None = None
    capabilities: Capabilities | None = None

    edge_cut: bool | None = None
    cut_width_cm: int | None = None
    boundary_signal: int | None = None
    """1 for S1, 2 for S2."""
    ultrasonic: bool | None = None
    ultrasonic_distance_cm: int | None = None
    rain_sensor: bool | None = None
    rain_delay_minutes: int | None = None
    cut_days: frozenset[int] | None = None
    """Mowing days numbered like `date.weekday()`, Monday is 0."""
    schedule: tuple[TimeInterval, ...] | None = None

    mower_date: date | None = None
    mower_time: time | None = None

    work_minutes: int | None = None
    charge_cycles: int | None = None
    faults: tuple[FaultRecord, ...] | None = None

    @property
    def state(self) -> StateCode | None:
        """State, or None if it is missing or unknown to the app."""
        return _lookup(StateCode, self.state_code)

    @property
    def activity(self) -> Activity | None:
        """Activity derived from the state."""
        return None if self.state is None else STATE_ACTIVITY[self.state]

    @property
    def error(self) -> ErrorCode | None:
        """Error, or None if it is missing or unknown to the app."""
        return _lookup(ErrorCode, self.error_code)

    @property
    def work_mode(self) -> WorkMode | None:
        """Work mode, or None if it is missing or unknown to the app."""
        return _lookup(WorkMode, self.work_mode_code)

    def apply(self, frame: Frame) -> bool:
        """Store the values of a frame. Returns False if there was nothing to store.

        Frames with an unexpected length or impossible values are ignored, so they
        never overwrite good data.
        """
        if frame.group != Group.MOWER:
            return False
        try:
            return self._apply(frame.command, frame.data)
        except ValueError:
            return False

    def _apply(self, command: int, data: bytes) -> bool:
        match command, len(data):
            case ((Command.GET_STATE | Command.NOTIFY_STATE), 1):
                self.state_code = data[0]
            case Command.NOTIFY_ERROR, 1:
                self.error_code = data[0]
            case (Command.GET_WORK_MODE, 1) | (Command.NOTIFY_WORK_MODE, 2):
                self.work_mode_code = data[0]
            case Command.GET_BATTERY, 6:
                if data[3] > 100:
                    return False
                self.charging = data[0] == 1
                self.battery_voltage = _u16(data[1:3]) / 10
                self.battery_level = data[3]
                self.charging_current = data[4] / 10
            case Command.GET_FIRMWARE, length if length:
                self.firmware = data.decode("utf-8", "replace").strip("\0 ")
            case Command.NOTIFY_CAPABILITIES, 3:
                self.capabilities = _parse_capabilities(data)
            case Command.GET_EDGE_CUT, 1:
                self.edge_cut = data[0] == 1
            case Command.GET_CUT_WIDTH, 1:
                self.cut_width_cm = data[0] * 10
            case Command.GET_BOUNDARY_SIGNAL, 1:
                self.boundary_signal = data[0]
            case Command.GET_ULTRASONIC, 1:
                self.ultrasonic = data[0] == 1
            case Command.GET_ULTRASONIC_DISTANCE, 1:
                self.ultrasonic_distance_cm = data[0]
            case Command.GET_RAIN_SENSOR, 1:
                self.rain_sensor = data[0] == 1
            case Command.GET_RAIN_DELAY, 2:
                self.rain_delay_minutes = _u16(data)
            case Command.GET_CUT_DAYS, 1:
                self.cut_days = decode_cut_days(data[0])
            case Command.GET_SCHEDULE, 12:
                self.schedule = _parse_schedule(data)
            case Command.GET_DATE, 4:
                self.mower_date = date(_u16(data[:2]), data[2], data[3])
            case Command.GET_TIME, 2:
                self.mower_time = time(data[0], data[1])
            case Command.GET_HEALTH, 5:
                self.work_minutes = _u16(data[:2]) * 60 + data[2]
                self.charge_cycles = _u16(data[3:5])
            case Command.GET_FAULTS, 28:
                self.faults = _parse_faults(data)
            case _:
                return False
        return True


def decode_cut_days(mask: int) -> frozenset[int]:
    """Decode the day mask. Bit 0 is Sunday in MOWAP."""
    return frozenset((bit - 1) % 7 for bit in range(7) if mask >> bit & 1)


def encode_cut_days(days: Collection[int]) -> bytes:
    """Encode days numbered like `date.weekday()`."""
    if any(day not in range(7) for day in days):
        raise ValueError("Days must be between 0 (Monday) and 6 (Sunday)")
    return bytes((sum(1 << (day + 1) % 7 for day in set(days)),))


def encode_schedule_interval(
    index: int, interval: TimeInterval, *, check: bool = True
) -> bytes:
    """Encode one interval. The app writes each of the three separately.

    `EMPTY_INTERVAL` is accepted so that a schedule can be written back as it was read.
    The app itself never sends it, so clearing an interval this way is unproven.
    Without `check` any interval is accepted, to write back what the mower reported.
    """
    if index not in range(SCHEDULE_INTERVALS):
        raise ValueError(f"Interval index must be 0 to {SCHEDULE_INTERVALS - 1}")
    if check and interval != EMPTY_INTERVAL and interval.start >= interval.end:
        raise ValueError("The interval must end after it starts")
    return bytes(
        (
            index,
            interval.start.hour,
            interval.start.minute,
            interval.end.hour,
            interval.end.minute,
        )
    )


def _lookup[E: (StateCode, ErrorCode, WorkMode)](
    enum: type[E], code: int | None
) -> E | None:
    try:
        return None if code is None else enum(code)
    except ValueError:
        return None


def _u16(data: bytes) -> int:
    return int.from_bytes(data, "big")


def _parse_schedule(data: bytes) -> tuple[TimeInterval, ...]:
    return tuple(
        TimeInterval(time(data[i], data[i + 1]), time(data[i + 2], data[i + 3]))
        for i in range(0, len(data), 4)
    )


def _parse_faults(data: bytes) -> tuple[FaultRecord, ...]:
    records = []
    for i in range(0, len(data), 7):
        entry = data[i : i + 7]
        if not entry[2] or not entry[3]:  # empty slot
            continue
        timestamp = datetime(_u16(entry[:2]), *entry[2:6])
        records.append(FaultRecord(timestamp, entry[6]))
    return tuple(records)


def _parse_capabilities(data: bytes) -> Capabilities:
    return Capabilities(
        language=data[0] in (1, 2),
        ultrasonic=bool(data[1] & 1 << 3),
        rain_sensor=bool(data[1] & 1 << 4),
        cut_width=bool(data[1] & 1 << 7),
        multi_area=bool(data[2] & 1 << 0),
        led=bool(data[2] & 1 << 2),
    )
