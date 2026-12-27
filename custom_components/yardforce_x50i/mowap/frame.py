"""Framing: 55 AA | length | group | command | [MAC] | data | checksum.

Length counts the bytes from group to the end of data. The checksum is the sum of all
preceding bytes modulo 256.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging

from .const import (
    DIRECT_MAC,
    FORBIDDEN_OPCODES,
    GROUPS_WITH_MAC,
    HEADER,
    HEARTBEAT_CLOUD,
    HEARTBEAT_DIRECT,
    MAC_LENGTH,
    Command,
    Group,
)
from .exceptions import ForbiddenCommandError

_LOGGER = logging.getLogger(__name__)

_OPCODE_LENGTH = 2
_MAX_PAYLOAD = 0xFF - _OPCODE_LENGTH


@dataclass(frozen=True, slots=True)
class Frame:
    """One decoded frame."""

    group: int
    command: int
    data: bytes = b""
    mac: bytes | None = None


def encode_frame(
    group: int, command: int, data: bytes = b"", mac: bytes | None = None
) -> bytes:
    """Build the bytes of one frame. Refuses reset and firmware update."""
    if (group, command) in FORBIDDEN_OPCODES:
        raise ForbiddenCommandError(
            f"Command {group:02X} {command:02X} must never be sent to the mower"
        )
    if mac is not None and len(mac) != MAC_LENGTH:
        raise ValueError(f"MAC must have {MAC_LENGTH} bytes, got {len(mac)}")
    payload = (mac or b"") + data
    if len(payload) > _MAX_PAYLOAD:
        raise ValueError(f"Payload of {len(payload)} bytes does not fit in a frame")
    body = HEADER + bytes((_OPCODE_LENGTH + len(payload), group, command)) + payload
    return body + bytes((sum(body) & 0xFF,))


def encode_command(
    command: Command, data: bytes = b"", mac: bytes = DIRECT_MAC
) -> bytes:
    """Build a frame of the mower group."""
    return encode_frame(Group.MOWER, command, data, mac)


HEARTBEAT = encode_frame(Group.LINK, HEARTBEAT_DIRECT)
CLOUD_HEARTBEAT = encode_frame(Group.LINK, HEARTBEAT_CLOUD)


class FrameDecoder:
    """Turns a TCP byte stream into frames.

    Frames may arrive split or joined. Bytes that do not form a valid frame are
    skipped. The app does not check checksums, so `checksum_errors` tells whether a
    real mower calculates them differently than expected.
    """

    def __init__(self) -> None:
        self._buffer = bytearray()
        self.checksum_errors = 0

    def feed(self, data: bytes) -> list[Frame]:
        """Add received bytes and return the frames completed by them."""
        self._buffer += data
        buffer = self._buffer
        frames: list[Frame] = []
        while True:
            start = buffer.find(HEADER)
            if start < 0:
                # The last byte may be the first half of a header.
                keep = 1 if buffer.endswith(HEADER[:1]) else 0
                del buffer[: len(buffer) - keep]
                return frames
            del buffer[:start]
            if len(buffer) < 3:
                return frames
            length = buffer[2]
            if length < _OPCODE_LENGTH:
                del buffer[:1]
                continue
            size = len(HEADER) + 1 + length + 1
            if len(buffer) < size:
                return frames
            raw = bytes(buffer[:size])
            if sum(raw[:-1]) & 0xFF != raw[-1]:
                self.checksum_errors += 1
                _LOGGER.warning("Skipping frame with a bad checksum: %s", raw.hex(" "))
                del buffer[:1]
                continue
            del buffer[:size]
            frames.append(_parse(raw))


def _parse(raw: bytes) -> Frame:
    group, command, payload = raw[3], raw[4], raw[5:-1]
    if group in GROUPS_WITH_MAC and len(payload) >= MAC_LENGTH:
        return Frame(group, command, payload[MAC_LENGTH:], payload[:MAC_LENGTH])
    return Frame(group, command, payload)
