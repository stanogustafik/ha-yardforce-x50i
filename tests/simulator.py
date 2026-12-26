"""A mower that speaks the protocol as MOWAP 1.5.2 expects it.

It is built from the same static analysis as the library, with its own framing code. It
shows that the library follows that analysis, not that a real X50i behaves this way.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable


def frame(group: int, command: int, payload: bytes = b"") -> bytes:
    body = bytes([0x55, 0xAA, 2 + len(payload), group, command]) + payload
    return body + bytes([sum(body) % 256])


class SimulatedMower:
    def __init__(self) -> None:
        self.mac = bytes.fromhex("A1B2C3D4E5F6")
        self.state = 14  # standby
        self.values: dict[int, bytes] = {
            0x4E: b"\x00",
            0x83: bytes.fromhex("0000CE4D0000"),  # 20.6 V, 77 %
            0x01: b"V1.02",
            0x11: b"\x02",
            0x13: bytes.fromhex("080009000A000B0000000000"),
            0x19: bytes.fromhex("07EA0C1A"),
            0x1B: bytes.fromhex("141A"),
            0x20: b"\x01",
            0x07: b"\x01",
            0x09: b"\x03",
            0x0B: b"\x01",
            0x54: b"\x00",
            0x56: b"\x1e",
            0x32: b"\x00\xb4",
        }
        self.heartbeat_reply: int | None = 5
        self.silent_commands: set[int] = set()
        self.split_replies = False
        self.received: list[bytes] = []
        self.heartbeats = 0
        self.host = "127.0.0.1"
        self.port = 0
        self._server: asyncio.Server | None = None
        self._writers: set[asyncio.StreamWriter] = set()

    async def __aenter__(self) -> SimulatedMower:
        self._server = await asyncio.start_server(self._serve, self.host, 0)
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *_: object) -> None:
        assert self._server
        self._server.close()
        self.disconnect()

    def disconnect(self) -> None:
        for writer in self._writers:
            writer.close()

    @property
    def commands(self) -> list[int]:
        """Opcodes received in the mower group, in order."""
        return [raw[4] for raw in self.received if raw[3] == 0]

    def push(self, command: int, data: bytes) -> None:
        """Send something the client did not ask for."""
        self._write(frame(0, command, self.mac + data))

    def set_state(self, state: int) -> None:
        self.state = state
        self.push(0x81, bytes([state]))

    def _write(self, raw: bytes) -> None:
        for writer in self._writers:
            for part in _split(raw) if self.split_replies else [raw]:
                writer.write(part)

    async def _serve(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        writer.transport.set_write_buffer_limits(0)
        self._writers.add(writer)
        try:
            while True:
                head = await reader.readexactly(3)
                raw = head + await reader.readexactly(head[2] + 1)
                assert raw[:2] == b"\x55\xaa"
                assert raw[-1] == sum(raw[:-1]) % 256
                self.received.append(raw)
                self._answer(raw[3], raw[4], raw[5:-1])
                if self.split_replies:
                    await asyncio.sleep(0)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self._writers.discard(writer)
            writer.close()

    def _answer(self, group: int, command: int, payload: bytes) -> None:
        if (group, command) == (3, 3):
            assert payload == b""
            self.heartbeats += 1
            if self.heartbeat_reply is not None:
                self._write(frame(0x30, 3, bytes([self.heartbeat_reply])))
            return
        assert group == 0
        assert payload[:6] == bytes(6), "direct mode uses an all-zero MAC"
        data = payload[6:]
        if command in self.silent_commands:
            return
        self._write(frame(0, command, self.mac + self._execute(command, data)))
        if command in (0x05, 0x06, 0x29):
            self.set_state({0x05: 12, 0x06: 1, 0x29: 14}[command])

    def _execute(self, command: int, data: bytes) -> bytes:
        if command == 0x30:
            return bytes([self.state])
        if command in self.values:
            return self.values[command]
        if command == 0x14:
            schedule = bytearray(self.values[0x13])
            schedule[data[0] * 4 : data[0] * 4 + 4] = data[1:]
            self.values[0x13] = bytes(schedule)
        elif command - 1 in self.values:  # setters, one above their getter
            self.values[command - 1] = data
        return b""


def _split(raw: bytes) -> Iterable[bytes]:
    return (raw[i : i + 1] for i in range(len(raw)))
