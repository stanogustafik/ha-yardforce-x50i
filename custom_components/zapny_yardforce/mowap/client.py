"""Async TCP client, connected to the mower itself (direct mode)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Collection
import contextlib
from datetime import datetime
import logging
from typing import Self

from .const import (
    DIRECT_HOST,
    DIRECT_MAC,
    DIRECT_PORT,
    HEARTBEAT_CLOUD,
    HEARTBEAT_DIRECT,
    NOTIFICATIONS,
    Command,
    Group,
)
from .exceptions import MowerConnectionError, MowerTimeoutError
from .frame import HEARTBEAT, Frame, FrameDecoder, encode_command
from .model import (
    MowerData,
    TimeInterval,
    encode_cut_days,
    encode_schedule_interval,
)

_LOGGER = logging.getLogger(__name__)

# Timing used by the app.
CONNECT_TIMEOUT = 20.0
REPLY_TIMEOUT = 5.0
HEARTBEAT_INTERVAL = 5.0
FIRST_REPLY_TIMEOUT = 27.5
COMMAND_GAP = 0.2

_MIN_SILENCE_MARGIN = 5.0

_STATUS = (Command.GET_STATE, Command.GET_WORK_MODE, Command.GET_BATTERY)

_SETTINGS = (
    Command.GET_CUT_DAYS,
    Command.GET_SCHEDULE,
    Command.GET_DATE,
    Command.GET_TIME,
    Command.GET_RAIN_SENSOR,
    Command.GET_RAIN_DELAY,
    Command.GET_ULTRASONIC,
    Command.GET_ULTRASONIC_DISTANCE,
    Command.GET_EDGE_CUT,
    Command.GET_CUT_WIDTH,
    Command.GET_BOUNDARY_SIGNAL,
)

type Listener = Callable[[], None]


class MowerClient:
    """One connection to a mower.

    The client never reconnects and never repeats a command on its own, so a lost
    reply cannot start the mower twice. After a disconnect, call `connect` again.
    """

    def __init__(
        self,
        host: str = DIRECT_HOST,
        port: int = DIRECT_PORT,
        *,
        connect_timeout: float = CONNECT_TIMEOUT,
        reply_timeout: float = REPLY_TIMEOUT,
        heartbeat_interval: float = HEARTBEAT_INTERVAL,
        first_reply_timeout: float = FIRST_REPLY_TIMEOUT,
        command_gap: float = COMMAND_GAP,
    ) -> None:
        self.host = host
        self.port = port
        self.data = MowerData()
        self.mac: bytes | None = None
        """MAC from the mower's replies, None while it reports only zeros."""
        self.online: bool | None = None
        """Whether the cloud sees the mower. None if unknown or connected directly."""
        self._target = DIRECT_MAC
        self._heartbeat = HEARTBEAT
        self._decoder = FrameDecoder()
        self._connect_timeout = connect_timeout
        self._reply_timeout = reply_timeout
        self._default_heartbeat_interval = heartbeat_interval
        self._first_reply_timeout = first_reply_timeout
        self._command_gap = command_gap

        self._heartbeat_interval = heartbeat_interval
        self._silence_timeout = first_reply_timeout
        self._interval_changed = asyncio.Event()
        self._writer: asyncio.StreamWriter | None = None
        self._task: asyncio.Task[None] | None = None
        self._connect_lock = asyncio.Lock()
        self._request_lock = asyncio.Lock()
        self._pending: tuple[Command, asyncio.Future[Frame]] | None = None
        self._listeners: list[Listener] = []

    async def __aenter__(self) -> Self:
        await self.connect()
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    @property
    def connected(self) -> bool:
        """Whether the connection is open."""
        return self._writer is not None

    def add_listener(self, listener: Listener) -> Callable[[], None]:
        """Call `listener` on new data and on disconnect. Returns a remover."""
        self._listeners.append(listener)

        def remove() -> None:
            with contextlib.suppress(ValueError):
                self._listeners.remove(listener)

        return remove

    async def connect(self) -> None:
        """Open the connection and start the heartbeat."""
        async with self._connect_lock:
            if self.connected:
                return
            await self._stop_task()
            try:
                async with asyncio.timeout(self._connect_timeout):
                    reader, writer = await self._open()
            except OSError as err:  # includes TimeoutError
                raise MowerConnectionError(
                    f"Cannot connect to {self.host}:{self.port}: {err!r}"
                ) from err
            self._heartbeat_interval = self._default_heartbeat_interval
            self._silence_timeout = self._first_reply_timeout
            self._interval_changed.clear()
            self._writer = writer
            self._task = asyncio.create_task(self._run(reader, writer))

    async def _open(self) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        """Open a connection that is ready for commands."""
        self._decoder = FrameDecoder()
        return await asyncio.open_connection(self.host, self.port)

    async def close(self) -> None:
        """Close the connection."""
        async with self._connect_lock:
            await self._stop_task()

    async def request(self, command: Command, data: bytes = b"") -> Frame:
        """Send a command and wait for the reply with the same opcode."""
        if command in NOTIFICATIONS:
            raise ValueError(f"{command.name} is only sent by the mower")
        raw = encode_command(command, data, self._target)
        async with self._request_lock:
            if (writer := self._writer) is None:
                raise MowerConnectionError("Not connected")
            reply: asyncio.Future[Frame] = asyncio.get_running_loop().create_future()
            self._pending = (command, reply)
            try:
                async with asyncio.timeout(self._reply_timeout):
                    await _send(writer, raw)
                    frame = await reply
            except TimeoutError as err:
                raise MowerTimeoutError(f"No reply to {command.name}") from err
            except OSError as err:
                raise MowerConnectionError(f"Cannot send {command.name}") from err
            finally:
                self._pending = None
            # The app also leaves a pause between commands.
            await asyncio.sleep(self._command_gap)
            return frame

    async def update(self) -> MowerData:
        """Read state, work mode and battery."""
        return await self._read(_STATUS)

    async def update_settings(self) -> MowerData:
        """Read the schedule, the clock and the sensor settings."""
        return await self._read(_SETTINGS)

    async def _read(self, commands: Collection[Command]) -> MowerData:
        """Send several reads.

        A mower may not support all of them. Commands without a reply are skipped, but
        if none is answered the last timeout is raised.
        """
        failure: MowerTimeoutError | None = None
        answered = False
        for command in commands:
            try:
                await self.request(command)
                answered = True
            except MowerTimeoutError as err:
                failure = err
        if failure and not answered:
            raise failure
        return self.data

    async def start(self) -> None:
        """Start mowing. This spins up the blades.

        The reply only confirms that the command arrived. Watch `data.state` to see
        whether the mower obeyed. The same applies to `stop` and `dock`.
        """
        await self.request(Command.START)

    async def stop(self) -> None:
        """Stop the mower where it is."""
        await self.request(Command.STOP)

    async def dock(self) -> None:
        """Send the mower to the charging station."""
        await self.request(Command.DOCK)

    async def set_cut_days(self, days: Collection[int]) -> None:
        """Set mowing days, numbered like `date.weekday()`."""
        await self.request(Command.SET_CUT_DAYS, encode_cut_days(days))

    async def set_schedule_interval(
        self, index: int, interval: TimeInterval, *, check: bool = True
    ) -> None:
        """Set one of the three mowing intervals (index 0 to 2)."""
        await self.request(
            Command.SET_SCHEDULE, encode_schedule_interval(index, interval, check=check)
        )

    async def set_rain_sensor(self, enabled: bool) -> None:
        """Turn the rain sensor on or off."""
        # The app sends 2 for off here, unlike the ultrasonic sensor.
        await self.request(Command.SET_RAIN_SENSOR, b"\x01" if enabled else b"\x02")

    async def set_rain_delay(self, minutes: int) -> None:
        """Set how long to wait after rain."""
        if not 0 <= minutes <= 60000:
            raise ValueError("Rain delay must be 0 to 60000 minutes")
        await self.request(Command.SET_RAIN_DELAY, minutes.to_bytes(2, "big"))

    async def set_ultrasonic(self, enabled: bool) -> None:
        """Turn the ultrasonic sensor on or off."""
        await self.request(Command.SET_ULTRASONIC, b"\x01" if enabled else b"\x00")

    async def set_ultrasonic_distance(self, centimeters: int) -> None:
        """Set the distance at which the ultrasonic sensor reacts."""
        if not 30 <= centimeters <= 60:
            raise ValueError("Ultrasonic distance must be 30 to 60 cm")
        await self.request(Command.SET_ULTRASONIC_DISTANCE, bytes((centimeters,)))

    async def set_edge_cut(self, enabled: bool) -> None:
        """Turn cutting along the boundary wire on or off."""
        await self.request(Command.SET_EDGE_CUT, b"\x01" if enabled else b"\x00")

    async def set_cut_width(self, centimeters: int) -> None:
        """Set the boundary width, 10 to 50 cm in steps of 10."""
        if centimeters not in range(10, 51, 10):
            raise ValueError("Width must be 10, 20, 30, 40 or 50 cm")
        await self.request(Command.SET_CUT_WIDTH, bytes((centimeters // 10,)))

    async def set_boundary_signal(self, signal: int) -> None:
        """Select boundary signal S1 or S2. It must match the charging station."""
        if signal not in (1, 2):
            raise ValueError("Signal must be 1 or 2")
        await self.request(Command.SET_BOUNDARY_SIGNAL, bytes((signal,)))

    async def set_clock(self, now: datetime) -> None:
        """Set date and time. Pass local time, the mower knows no time zone."""
        await self.request(
            Command.SET_DATE,
            now.year.to_bytes(2, "big") + bytes((now.month, now.day)),
        )
        await self.request(Command.SET_TIME, bytes((now.hour, now.minute)))

    async def _stop_task(self) -> None:
        if (task := self._task) is None:
            return
        self._task = None
        task.cancel()
        await asyncio.wait([task])
        # A task cancelled before its first step never reaches its own cleanup.
        if (writer := self._writer) is not None:
            self._writer = None
            writer.close()

    async def _run(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        reason = "closed"
        heartbeat = asyncio.create_task(self._send_heartbeats(writer))
        try:
            await self._receive(reader)
            reason = "the mower closed the connection"
        except TimeoutError:
            reason = "the mower stopped responding"
        except OSError as err:
            reason = str(err)
        finally:
            heartbeat.cancel()
            writer.close()
            self._writer = None
            _LOGGER.debug("Disconnected from %s: %s", self.host, reason)
            if self._pending and not self._pending[1].done():
                self._pending[1].set_exception(
                    MowerConnectionError(f"Connection lost: {reason}")
                )
            self._notify()

    async def _receive(self, reader: asyncio.StreamReader) -> None:
        while True:
            async with asyncio.timeout(self._silence_timeout):
                data = await reader.read(1024)
            if not data:
                return
            changed = False
            for frame in self._decoder.feed(data):
                _LOGGER.debug("Received %s", frame)
                changed |= self._handle(frame)
            if changed:
                self._notify()

    def _handle(self, frame: Frame) -> bool:
        if frame.group == Group.LINK_REPLY:
            if frame.command in (HEARTBEAT_CLOUD, HEARTBEAT_DIRECT) and frame.data:
                self._set_heartbeat_interval(frame.data[0])
            return False
        if frame.mac and any(frame.mac):
            self.mac = frame.mac
        changed = self.data.apply(frame)
        if (
            frame.group == Group.MOWER
            and self._pending
            and self._pending[0] == frame.command
            and not self._pending[1].done()
        ):
            self._pending[1].set_result(frame)
        return changed

    def _set_heartbeat_interval(self, seconds: int) -> None:
        if seconds <= 0:
            return
        self._silence_timeout = max(seconds * 1.5, seconds + _MIN_SILENCE_MARGIN)
        if seconds != self._heartbeat_interval:
            self._heartbeat_interval = seconds
            self._interval_changed.set()

    async def _send_heartbeats(self, writer: asyncio.StreamWriter) -> None:
        with contextlib.suppress(OSError):  # the receiver reports the disconnect
            while True:
                await _send(writer, self._heartbeat)
                await self._wait_for_next_heartbeat()

    async def _wait_for_next_heartbeat(self) -> None:
        """Sleep for one interval, starting over when the mower changes it."""
        while True:
            try:
                async with asyncio.timeout(self._heartbeat_interval):
                    await self._interval_changed.wait()
            except TimeoutError:
                return
            self._interval_changed.clear()

    def _notify(self) -> None:
        for listener in list(self._listeners):
            try:
                listener()
            except Exception:
                _LOGGER.exception("Listener failed")


async def _send(writer: asyncio.StreamWriter, raw: bytes) -> None:
    _LOGGER.debug("Sending %s", raw.hex(" "))
    writer.write(raw)
    await writer.drain()
