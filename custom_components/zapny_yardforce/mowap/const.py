"""Constants of the MOWAP protocol, taken from MOWAP 1.5.2.

The activity mapping is adapted from cloudhawk-mower, see THIRD_PARTY_NOTICES.md.
"""

from __future__ import annotations

from enum import IntEnum, StrEnum

DIRECT_HOST = "11.11.11.254"
DIRECT_PORT = 8088

HEADER = b"\x55\xaa"
MAC_LENGTH = 6
DIRECT_MAC = bytes(MAC_LENGTH)
"""The app addresses the mower with an all-zero MAC in direct mode."""


class Group(IntEnum):
    """First opcode byte."""

    MOWER = 0x00
    LOGIN = 0x01
    DEVICE = 0x02
    LINK = 0x03
    LOGIN_REPLY = 0x10
    DEVICE_REPLY = 0x20
    LINK_REPLY = 0x30


GROUPS_WITH_MAC = frozenset({Group.MOWER, Group.DEVICE, Group.DEVICE_REPLY})

HEARTBEAT_CLOUD = 0x02
HEARTBEAT_DIRECT = 0x03

LOGIN_FIND_SERVER = 0x02
LOGIN_JOIN = 0x03
DEVICE_ONLINE = 0x01
DEVICE_ONLINE_CHANGED = 0x02
DEVICE_SUBSCRIBE = 0x03

FORBIDDEN_OPCODES = frozenset(
    {
        (0x00, 0x0F),  # factory reset
        (0x03, 0x04),  # firmware update
    }
)


class Command(IntEnum):
    """Second opcode byte in the mower group.

    Reset is left out on purpose. PIN and PUK are left out because the integration
    does not need them and they should not end up in logs.
    """

    GET_FIRMWARE = 0x01
    START = 0x05
    DOCK = 0x06
    STOP = 0x29

    GET_EDGE_CUT = 0x07
    SET_EDGE_CUT = 0x08
    GET_CUT_WIDTH = 0x09
    SET_CUT_WIDTH = 0x0A
    GET_BOUNDARY_SIGNAL = 0x0B
    SET_BOUNDARY_SIGNAL = 0x0C
    GET_CUT_DAYS = 0x11
    SET_CUT_DAYS = 0x12
    GET_SCHEDULE = 0x13
    SET_SCHEDULE = 0x14
    GET_FAULTS = 0x15
    GET_HEALTH = 0x18
    GET_DATE = 0x19
    SET_DATE = 0x1A
    GET_TIME = 0x1B
    SET_TIME = 0x1C
    GET_RAIN_SENSOR = 0x20
    SET_RAIN_SENSOR = 0x21
    GET_RAIN_DELAY = 0x32
    SET_RAIN_DELAY = 0x33
    GET_ULTRASONIC = 0x54
    SET_ULTRASONIC = 0x55
    GET_ULTRASONIC_DISTANCE = 0x56
    SET_ULTRASONIC_DISTANCE = 0x57

    GET_STATE = 0x30
    GET_WORK_MODE = 0x4E
    GET_BATTERY = 0x83

    # Sent by the mower on its own.
    NOTIFY_STATE = 0x81
    NOTIFY_ERROR = 0x82
    NOTIFY_WORK_MODE = 0x84
    NOTIFY_CAPABILITIES = 0xFD


NOTIFICATIONS = frozenset(
    {
        Command.NOTIFY_STATE,
        Command.NOTIFY_ERROR,
        Command.NOTIFY_WORK_MODE,
        Command.NOTIFY_CAPABILITIES,
    }
)


class StateCode(IntEnum):
    """Mower state (`display_array` in the app)."""

    RUNNING = 0
    RETURNING_HOME = 1
    OUTSIDE_BOUNDARY = 2
    NO_SIGNAL = 3
    LIFTED = 4
    SLOPE = 5
    PIT = 6
    LOW_BATTERY = 7
    WAITING = 8
    SPARE_TIME = 9
    CLOSE_COVER = 10
    CHARGING = 11
    CUTTING = 12
    TRAPPED = 13
    STANDBY = 14
    MANUAL_OPERATION = 15
    TURNED_OVER = 16
    M1_BRAKE = 17
    M2_BRAKE = 18


class Activity(StrEnum):
    """What the mower is doing.

    The values equal Home Assistant's `LawnMowerActivity`, so the entity can use them
    directly.
    """

    MOWING = "mowing"
    RETURNING = "returning"
    DOCKED = "docked"
    PAUSED = "paused"
    ERROR = "error"


STATE_ACTIVITY: dict[StateCode, Activity] = {
    StateCode.RUNNING: Activity.MOWING,
    StateCode.RETURNING_HOME: Activity.RETURNING,
    StateCode.OUTSIDE_BOUNDARY: Activity.ERROR,
    StateCode.NO_SIGNAL: Activity.ERROR,
    StateCode.LIFTED: Activity.ERROR,
    StateCode.SLOPE: Activity.ERROR,
    StateCode.PIT: Activity.ERROR,
    StateCode.LOW_BATTERY: Activity.RETURNING,
    StateCode.WAITING: Activity.PAUSED,
    StateCode.SPARE_TIME: Activity.DOCKED,
    StateCode.CLOSE_COVER: Activity.PAUSED,
    StateCode.CHARGING: Activity.DOCKED,
    StateCode.CUTTING: Activity.MOWING,
    StateCode.TRAPPED: Activity.ERROR,
    StateCode.STANDBY: Activity.PAUSED,
    StateCode.MANUAL_OPERATION: Activity.ERROR,
    StateCode.TURNED_OVER: Activity.ERROR,
    StateCode.M1_BRAKE: Activity.ERROR,
    StateCode.M2_BRAKE: Activity.ERROR,
}


class ErrorCode(IntEnum):
    """Fault code (`fault_array` in the app, indexed in decimal).

    cloudhawk-mower lists ERROR1 and later as 0x10, 0x11 and so on. MOWAP uses the
    byte directly as an array index, which makes ERROR1 0x0A.
    """

    NONE = 0
    LOW_BATTERY = 1
    NO_SIGNAL = 2
    OUTSIDE_BOUNDARY = 3
    PIT = 4
    SLOPE = 5
    LIFTED = 6
    M1_BRAKE = 7
    M2_BRAKE = 8
    TURNED_OVER = 9
    ERROR1 = 10
    ERROR20L = 11
    ERROR21 = 12
    ERROR22 = 13
    ERROR23 = 14
    ERROR24 = 15
    ERROR3 = 16
    ERROR4 = 17
    TRAPPED = 18
    ERROR20M = 19
    I2C_ERROR = 20
    ERROR20R = 28


class WorkMode(IntEnum):
    """Work mode (`work_mode_array` in the app)."""

    STANDBY = 0
    RUN = 1
    HOME = 2
    CHARGE = 3
