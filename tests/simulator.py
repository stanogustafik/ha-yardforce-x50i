"""A mower that speaks the protocol as MOWAP 1.5.2 expects it.

It is built from the same static analysis as the library, with its own framing code. It
shows that the library follows that analysis, not that a real X50i behaves this way.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from datetime import date, datetime, timedelta
import json

from aiohttp import web


def frame(group: int, command: int, payload: bytes = b"") -> bytes:
    body = bytes([0x55, 0xAA, 2 + len(payload), group, command]) + payload
    return body + bytes([sum(body) % 256])


class SimulatedMower:
    def __init__(self) -> None:
        self.mac = bytes.fromhex("A1B2C3D4E5F6")
        self.addressed_as = bytes(6)  # direct mode uses an all-zero MAC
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
        self.enforces_hours = True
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
                self._answer(raw[3], raw[4], raw[5:-1], writer)
                if self.split_replies:
                    await asyncio.sleep(0)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self._writers.discard(writer)
            writer.close()

    def _answer(
        self,
        group: int,
        command: int,
        payload: bytes,
        writer: asyncio.StreamWriter,
    ) -> None:
        if (group, command) == (3, 3):
            assert payload == b""
            self.heartbeats += 1
            if self.heartbeat_reply is not None:
                self._write(frame(0x30, 3, bytes([self.heartbeat_reply])))
            return
        assert group == 0
        assert payload[:6] == self.addressed_as
        data = payload[6:]
        if command in self.silent_commands:
            return
        self._write(frame(0, command, self.mac + self._execute(command, data)))
        if command == 0x05 and self.enforces_hours and not self._working_hours():
            self.set_state(9)  # spare time, as reported from a real X50i
        elif command in (0x05, 0x06, 0x29):
            self.set_state({0x05: 12, 0x06: 1, 0x29: 14}[command])

    def advance_clock(self) -> None:
        """Let a minute pass on the mower's own clock."""
        today, now = self.values[0x19], self.values[0x1B]
        year = int.from_bytes(today[:2], "big")
        later = datetime(year, *today[2:], *now) + timedelta(minutes=1)
        self.values[0x19] = later.year.to_bytes(2, "big") + bytes(
            (later.month, later.day)
        )
        self.values[0x1B] = bytes((later.hour, later.minute))

    def _working_hours(self) -> bool:
        """Whether the mower's own hours allow mowing, judged by its own clock."""
        today, now, hours = self.values[0x19], self.values[0x1B], self.values[0x13]
        day = date(int.from_bytes(today[:2], "big"), today[2], today[3])
        return bool(self.values[0x11][0] >> day.isoweekday() % 7 & 1) and any(
            hours[i : i + 2] <= now < hours[i + 2 : i + 4] for i in range(0, 12, 4)
        )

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


class SimulatedCloud(SimulatedMower):
    """The MOWAP cloud with one mower behind it.

    One port plays the entry server and the work server.
    """

    ALIAS = "alias-1"
    PASSWORD = "Heslo123"
    # MD5 of the password in upper case, computed independently of the library.
    PASSWORD_HASH = "29D847FFCE86B63C39A756A25B198751"

    def __init__(self) -> None:
        super().__init__()
        self.addressed_as = self.mac
        self.online: bool | None = True
        self.accepts = True
        self.logins: list[int] = []
        self.http: list[tuple[str, dict[str, str], str | None]] = []
        self.login_answer: dict = {
            "success": True,
            "token": "token-1",
            "alias": self.ALIAS,
            "nickName": "",
            "imageName": "",
        }
        self.devices = [(self.mac.hex().upper(), "Kosa")]
        self.model: str | None = "X50i"
        self.api_url = ""

    async def __aenter__(self) -> SimulatedCloud:
        await super().__aenter__()
        app = web.Application()
        app.router.add_post("/api/user/simpleLogin", self._http_login)
        app.router.add_get("/api/device/deviceList", self._http_devices)
        self._runner = web.AppRunner(app)
        await self._runner.setup()
        site = web.TCPSite(self._runner, self.host, 0)
        await site.start()
        port = self._runner.addresses[0][1]
        self.api_url = f"http://{self.host}:{port}/api"
        return self

    async def __aexit__(self, *_: object) -> None:
        await super().__aexit__()
        await self._runner.cleanup()

    def set_online(self, online: bool) -> None:
        self.online = online
        self._write(frame(0x20, 2, self.mac + bytes([online])))

    async def _http_login(self, request: web.Request) -> web.Response:
        form = dict(await request.post())
        self.http.append(("login", form, request.headers.get("sign")))
        answer = self.login_answer
        if answer["success"] and form["password"] != self.PASSWORD_HASH:
            answer = {"success": False, "code": 104}
        return web.Response(text=json.dumps(answer))

    async def _http_devices(self, request: web.Request) -> web.Response:
        query = dict(request.query)
        self.http.append(("devices", query, request.headers.get("sign")))
        size = int(query["pageSize"])
        first = (int(query["pageNumber"]) - 1) * size
        datas = [
            {
                "wDevice": {
                    "mac": mac,
                    "deviceName": name,
                    "online": True,
                    "model": self.model,
                }
            }
            for mac, name in self.devices[first : first + size]
        ]
        return web.Response(text=json.dumps({"success": True, "datas": datas}))

    def _answer(
        self,
        group: int,
        command: int,
        payload: bytes,
        writer: asyncio.StreamWriter,
    ) -> None:
        if group == 1:
            self.logins.append(command)
            alias, password = self.ALIAS.encode(), self.PASSWORD_HASH.encode()
            valid = payload == (
                bytes([len(alias)]) + alias + bytes([len(password)]) + password
            )
            if command == 2:
                address = bytes([127, 0, 0, 1]) + self.port.to_bytes(2, "big")
                writer.write(frame(0x10, 2, address))
            else:
                writer.write(frame(0x10, 3, bytes([valid and self.accepts])))
        elif (group, command) == (2, 3):
            assert payload == self.mac
            if self.online is not None:
                writer.write(frame(0x20, 1, self.mac + bytes([self.online])))
        elif (group, command) == (3, 2):
            assert payload == b""
            self.heartbeats += 1
            writer.write(frame(0x30, 2, b"\x05"))
        elif self.online is not False:
            super()._answer(group, command, payload, writer)


def _split(raw: bytes) -> Iterable[bytes]:
    return (raw[i : i + 1] for i in range(len(raw)))
