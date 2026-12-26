"""Keeps the connection to the mower and its data up to date."""

from __future__ import annotations

from collections.abc import Awaitable
from dataclasses import dataclass
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, UPDATE_INTERVAL
from .mowap import Command, MowerClient, MowerData, MowerError, MowerTimeoutError

if TYPE_CHECKING:
    from .schedule import MowingSchedule

_LOGGER = logging.getLogger(__name__)

type MowerConfigEntry = ConfigEntry[MowerRuntimeData]


@dataclass(slots=True)
class MowerRuntimeData:
    """What a loaded mower consists of."""

    coordinator: MowerCoordinator
    schedule: MowingSchedule


class MowerCoordinator(DataUpdateCoordinator[MowerData]):
    """Polls the mower, passes on what it reports by itself and reconnects."""

    config_entry: MowerConfigEntry

    def __init__(self, hass: HomeAssistant, entry: MowerConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=UPDATE_INTERVAL,
        )
        self.client = MowerClient(entry.data[CONF_HOST], entry.data[CONF_PORT])
        entry.async_on_unload(self.client.add_listener(self._handle_push))
        entry.async_on_unload(self.client.close)
        entry.async_on_unload(
            hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._handle_stop)
        )

    async def _async_update_data(self) -> MowerData:
        try:
            await self.client.connect()
            if self.client.data.firmware is None:
                await self._read_firmware()
            return await self.client.update()
        except MowerError as err:
            # A mower that stopped answering gets a fresh connection next time.
            await self.client.close()
            raise UpdateFailed(str(err)) from err

    async def _read_firmware(self) -> None:
        try:
            await self.client.request(Command.GET_FIRMWARE)
        except MowerTimeoutError:
            _LOGGER.debug("The mower did not report its firmware version")
            self.client.data.firmware = ""  # do not ask on every update

    @callback
    def _handle_push(self) -> None:
        if self.client.connected:
            # Not async_set_updated_data, which would postpone the next poll.
            self.async_update_listeners()
        elif self.last_update_success:
            self.async_set_update_error(UpdateFailed("Connection to the mower lost"))

    async def _handle_stop(self, _: Event) -> None:
        await self.client.close()

    async def async_read_mower_schedule(self) -> dict[str, Any] | None:
        """Read the schedule stored in the mower itself."""
        try:
            await self.client.request(Command.GET_CUT_DAYS)
            await self.client.request(Command.GET_SCHEDULE)
        except MowerError:
            return None
        data = self.client.data
        if data.cut_days is None or data.schedule is None:
            return None
        return {
            "days": sorted(data.cut_days),
            "intervals": [
                {"start": f"{i.start:%H:%M}", "end": f"{i.end:%H:%M}"}
                for i in data.schedule
                if i.start != i.end
            ],
        }

    async def async_execute(self, command: Awaitable[None]) -> None:
        """Run a client command and read the resulting state."""
        try:
            await command
        except MowerTimeoutError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="no_reply"
            ) from err
        except MowerError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="not_connected"
            ) from err
        await self.async_request_refresh()
