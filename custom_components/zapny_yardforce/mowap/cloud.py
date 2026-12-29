"""The mower through the cloud of the MOWAP app.

The app signs in over HTTP once to learn the account's alias and its mowers. Commands
then travel over TCP in the same frames as in direct mode, addressed by the mower's MAC:

1. The entry server gets the alias and the password hash and names a work server.
2. The work server gets the same and accepts or refuses the account.
3. A subscription asks it to pass on what the mower reports.

Nothing here is encrypted, because the cloud offers no encrypted way. The password
travels as an unsalted MD5 hash, so the login frames are never logged.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
import hashlib
import logging
from typing import Any

import aiohttp

from .client import MowerClient
from .const import (
    DEVICE_ONLINE,
    DEVICE_ONLINE_CHANGED,
    DEVICE_SUBSCRIBE,
    LOGIN_FIND_SERVER,
    LOGIN_JOIN,
    Command,
    Group,
)
from .exceptions import (
    AccountLockedError,
    MowerAuthError,
    MowerConnectionError,
    MowerOfflineError,
)
from .frame import CLOUD_HEARTBEAT, Frame, FrameDecoder, encode_frame

_LOGGER = logging.getLogger(__name__)

CLOUD_HOST = "sumec.yunext.com"
CLOUD_PORT = 33491
API_URL = f"http://{CLOUD_HOST}/sumec/api"

# Every copy of the app sends the same two values.
_ACCESS_KEY = "6F26BEF41FF9DA946041CCA023275A0D"
_SIGN_SALT = "54F65734A59C4D44B18F5F7AC29FB104"

_HTTP_TIMEOUT = aiohttp.ClientTimeout(total=20)
_PAGE_SIZE = 8
_MAX_PAGES = 10

_WRONG_PASSWORD = (104, 123)
_NO_SUCH_USER = 105
_LOCKED = 124


@dataclass(frozen=True, slots=True)
class CloudAccount:
    """What is needed to connect without signing in again."""

    alias: str
    password_hash: str
    mowers: Mapping[bytes, str]
    """Names of the account's mowers by MAC."""
    models: Mapping[bytes, str]
    """What the cloud calls their models, where it says so."""


async def sign_in(
    session: aiohttp.ClientSession, username: str, password: str
) -> CloudAccount:
    """Sign in like the app and list the mowers.

    The cloud then signs the account out of the app on other devices.
    """
    password_hash = _md5(password)
    headers = {"sign": _md5(username + _SIGN_SALT)}
    login = await _call(
        session.post(
            f"{API_URL}/user/simpleLogin",
            data={
                "userName": username,
                "password": password_hash,
                "appType": "1",
                "phoneModel": "Home Assistant",
                "appVersion": "1.5.2",
                "osVersion": "14",
                "accessKey": _ACCESS_KEY,
            },
            headers=headers,
            timeout=_HTTP_TIMEOUT,
        )
    )
    mowers: dict[bytes, str] = {}
    models: dict[bytes, str] = {}
    try:
        alias, token = str(login["alias"]), str(login["token"])
        for page in range(1, _MAX_PAGES + 1):
            answer = await _call(
                session.get(
                    f"{API_URL}/device/deviceList",
                    params={
                        "pageNumber": str(page),
                        "pageSize": str(_PAGE_SIZE),
                        "token": token,
                        "accessKey": _ACCESS_KEY,
                    },
                    headers=headers,
                    timeout=_HTTP_TIMEOUT,
                )
            )
            items = answer.get("datas") or []
            for item in items:
                device = item["wDevice"]
                mac = bytes.fromhex(device["mac"].replace(":", "").replace("-", ""))
                mowers[mac] = device.get("deviceName") or mac.hex()
                if isinstance(model := device.get("model"), str):
                    models[mac] = model
            if len(items) < _PAGE_SIZE:
                break
    except (AttributeError, KeyError, TypeError, ValueError) as err:
        raise MowerConnectionError(f"Unexpected answer of the cloud: {err!r}") from err
    return CloudAccount(alias, password_hash, mowers, models)


async def _call(request: Any) -> dict[str, Any]:
    try:
        async with request as response:
            response.raise_for_status()
            answer = await response.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        # The error may quote the URL with the token, so only its type is passed on.
        raise MowerConnectionError(
            f"The cloud did not answer: {type(err).__name__}"
        ) from None
    if not isinstance(answer, dict):
        raise MowerConnectionError("Unexpected answer of the cloud")
    if answer.get("success") is True:
        return answer
    code = answer.get("code")
    if code == _LOCKED:
        raise AccountLockedError("The account is locked")
    if code in _WRONG_PASSWORD or code == _NO_SUCH_USER:
        raise MowerAuthError("Wrong user name or password")
    raise MowerConnectionError(f"The cloud refused the request with code {code}")


class CloudMowerClient(MowerClient):
    """One connection to a mower through the cloud."""

    def __init__(
        self,
        alias: str,
        password_hash: str,
        mac: bytes,
        host: str = CLOUD_HOST,
        port: int = CLOUD_PORT,
        **options: float,
    ) -> None:
        super().__init__(host, port, **options)
        self.mac = mac
        self._target = mac
        self._heartbeat = CLOUD_HEARTBEAT
        self._credentials = b"".join(
            bytes((len(raw),)) + raw for raw in (alias.encode(), password_hash.encode())
        )
        self._refused = False

    async def _open(self) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        if self._refused:
            # Trying a wrong password again and again would lock the account.
            raise MowerAuthError("The cloud refused the account")
        self.online = None
        _, writer, reply = await self._log_in(self.host, self.port, LOGIN_FIND_SERVER)
        writer.close()
        if len(reply.data) < 6:
            raise MowerConnectionError("The cloud named no work server")
        host = ".".join(str(byte) for byte in reply.data[:4])
        port = int.from_bytes(reply.data[4:6], "big")
        _LOGGER.debug("Work server is %s:%s", host, port)
        reader, writer, reply = await self._log_in(host, port, LOGIN_JOIN)
        if reply.data[:1] != b"\x01":
            writer.close()
            self._refused = True
            raise MowerAuthError("The cloud refused the account")
        writer.write(encode_frame(Group.DEVICE, DEVICE_SUBSCRIBE, mac=self._target))
        return reader, writer

    async def _log_in(
        self, host: str, port: int, command: int
    ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter, Frame]:
        """Send the account to a server and return its answer."""
        reader, writer = await asyncio.open_connection(host, port)
        self._decoder = FrameDecoder()
        try:
            writer.write(encode_frame(Group.LOGIN, command, self._credentials))
            await writer.drain()
            while data := await reader.read(1024):
                answer = None
                for frame in self._decoder.feed(data):
                    if (frame.group, frame.command) == (Group.LOGIN_REPLY, command):
                        answer = frame
                    else:
                        self._handle(frame)
                if answer:
                    return reader, writer, answer
        except BaseException:
            writer.close()
            raise
        writer.close()
        raise MowerConnectionError("The cloud closed the connection during login")

    async def request(self, command: Command, data: bytes = b"") -> Frame:
        """Send a command and wait for the reply with the same opcode."""
        if self.connected and self.online is False:
            # The cloud might deliver a start later, when nobody expects it.
            raise MowerOfflineError("The mower is offline")
        return await super().request(command, data)

    def _handle(self, frame: Frame) -> bool:
        if frame.mac is not None and frame.mac != self._target:
            return False  # another mower of the account
        if frame.group == Group.DEVICE_REPLY:
            if frame.command not in (DEVICE_ONLINE, DEVICE_ONLINE_CHANGED):
                return False
            if len(frame.data) != 1:
                return False
            was_online, self.online = self.online, frame.data == b"\x01"
            return self.online != was_online
        return super()._handle(frame)


def _md5(text: str) -> str:
    return hashlib.md5(text.encode(), usedforsecurity=False).hexdigest().upper()
