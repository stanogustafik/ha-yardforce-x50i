"""Client library for the MOWAP protocol used by the Yard Force X50i.

Derived from static analysis of the MOWAP 1.5.2 Android app. It has not been tested
against a real mower. This package has no Home Assistant dependency.
"""

from .client import MowerClient
from .const import (
    DIRECT_HOST,
    DIRECT_PORT,
    Activity,
    Command,
    ErrorCode,
    StateCode,
    WorkMode,
)
from .exceptions import (
    ForbiddenCommandError,
    MowerConnectionError,
    MowerError,
    MowerTimeoutError,
)
from .frame import Frame, FrameDecoder, encode_command, encode_frame
from .model import (
    EMPTY_INTERVAL,
    Capabilities,
    FaultRecord,
    MowerData,
    TimeInterval,
)

__version__ = "0.2.0"

__all__ = [
    "DIRECT_HOST",
    "DIRECT_PORT",
    "EMPTY_INTERVAL",
    "Activity",
    "Capabilities",
    "Command",
    "ErrorCode",
    "FaultRecord",
    "ForbiddenCommandError",
    "Frame",
    "FrameDecoder",
    "MowerClient",
    "MowerConnectionError",
    "MowerData",
    "MowerError",
    "MowerTimeoutError",
    "StateCode",
    "TimeInterval",
    "WorkMode",
    "encode_command",
    "encode_frame",
]
