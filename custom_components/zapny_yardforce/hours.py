"""The working hours stored in the mower.

Outside them the mower refuses to start ("spare time"), also on command. It has one set
of times for all its mowing days, so Home Assistant writes those of one day at a time.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import time
import logging
from typing import Any

from homeassistant.util import dt as dt_util

from .coordinator import MowerCoordinator, translated_errors
from .mowap import Command, MowerError, MowerTimeoutError
from .mowap.model import SCHEDULE_INTERVALS, TimeInterval

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Hours:
    """Working hours: days numbered like `date.weekday()` and times for all of them."""

    days: frozenset[int] = frozenset()
    intervals: tuple[TimeInterval, ...] = ()

    def allow(self, day: int, at: time) -> bool:
        """Whether the mower may work at this time."""
        return day in self.days and any(i.start <= at < i.end for i in self.intervals)

    def as_dict(self) -> dict[str, Any]:
        """Convert to JSON types."""
        return {
            "days": sorted(self.days),
            "intervals": [
                [f"{i.start:%H:%M}", f"{i.end:%H:%M}"] for i in self.intervals
            ],
        }

    @classmethod
    def from_dict(cls, stored: dict[str, Any]) -> Hours:
        """Read what `as_dict` returned."""
        return cls(
            frozenset(stored["days"]),
            tuple(
                TimeInterval(time.fromisoformat(start), time.fromisoformat(end))
                for start, end in stored["intervals"]
            ),
        )


@dataclass(slots=True)
class TakenHours:
    """What is known while Home Assistant decides about the hours."""

    own: Hours
    """The mower's own hours, to be put back."""
    written: Hours | None = None
    """What was written last. None if that did not finish."""
    reported: Hours | None = None
    """What the mower made of it."""

    def as_dict(self) -> dict[str, Any]:
        """Convert to JSON types."""
        return {
            "own": self.own.as_dict(),
            "written": self.written and self.written.as_dict(),
            "reported": self.reported and self.reported.as_dict(),
        }

    @classmethod
    def from_dict(cls, stored: dict[str, Any]) -> TakenHours:
        """Read what `as_dict` returned."""
        return cls(
            Hours.from_dict(stored["own"]),
            stored["written"] and Hours.from_dict(stored["written"]),
            stored["reported"] and Hours.from_dict(stored["reported"]),
        )


class WorkingHours:
    """Writes working hours to the mower and puts its own ones back."""

    def __init__(
        self, coordinator: MowerCoordinator, save: Callable[[], Awaitable[None]]
    ) -> None:
        self._client = coordinator.client
        self._save = save
        self._lock = asyncio.Lock()
        self.taken: TakenHours | None = None
        """None while the mower has its own hours. Stored, so they are never lost."""

    def is_written(self, wanted: Hours | None) -> bool:
        """Whether the mower has these hours already. None stands for its own ones."""
        if self.taken is None:
            return wanted is None
        return wanted is not None and self.taken.written == wanted

    def forget_written(self) -> None:
        """Write again next time, in case somebody changed the hours in the app."""
        if self.taken:
            self.taken.written = None

    async def async_allow_now(self) -> bool:
        """Whether the hours in the mower allow mowing now."""
        now = dt_util.as_local(dt_util.now())
        async with self._lock:
            with translated_errors():
                await self._async_set_clock()
                hours = await self._async_read()
        return hours is not None and hours.allow(now.weekday(), now.time())

    async def async_write(self, get_wanted: Callable[[], Hours | None]) -> None:
        """Bring the mower to the wanted hours. None puts its own ones back."""
        async with self._lock:
            # Asked only now, because it may have changed while waiting for the lock.
            wanted = get_wanted()
            if self.is_written(wanted):
                return
            with translated_errors():
                if wanted is None:
                    await self._async_put_back()
                else:
                    await self._async_write(wanted)
            await self._save()

    async def _async_write(self, wanted: Hours) -> None:
        if (taken := self.taken) is None:
            if (own := await self._async_read()) is None:
                raise MowerError("The working hours cannot be read")
            self.taken = taken = TakenHours(own)
        taken.written = None
        await self._save()
        if wanted.days:
            await self._async_set_clock()
            # Unused ones repeat the last, as leaving one empty is not known to work.
            unused = SCHEDULE_INTERVALS - len(wanted.intervals)
            await self._async_write_intervals(
                wanted.intervals + wanted.intervals[-1:] * unused
            )
        await self._client.set_cut_days(wanted.days)
        taken.reported = await self._async_read()
        taken.written = wanted
        if taken.reported is None or taken.reported.days != wanted.days:
            _LOGGER.warning("The mower did not confirm its new working hours")
        _LOGGER.debug("Working hours %s, reported %s", wanted, taken.reported)

    async def _async_put_back(self) -> None:
        assert (taken := self.taken)
        if (current := await self._async_read()) is None:
            raise MowerError("The working hours cannot be read")
        # If somebody has set new ones in the app, they stay.
        if taken.written is None or current == taken.reported:
            taken.written = None
            await self._save()
            # Without days first, so that no mixture of hours can start the mower.
            await self._client.set_cut_days(())
            await self._async_write_intervals(taken.own.intervals)
            if taken.own.days:
                await self._client.set_cut_days(taken.own.days)
        self.taken = None

    async def async_explain_refusal(self) -> None:
        """Log why the mower may have refused to start, and write the hours anew."""
        data = self._client.data
        async with self._lock:
            try:
                hours = await self._async_read()
                await self._client.request(Command.GET_DATE)
                await self._client.request(Command.GET_TIME)
            except MowerError as err:
                _LOGGER.debug("Cannot read the clock of the mower: %r", err)
                return
            self.forget_written()
        _LOGGER.warning(
            "The mower refused to start outside its working hours. "
            "Its clock: %s %s, its hours: %s",
            data.mower_date,
            data.mower_time,
            hours and hours.as_dict(),
        )

    async def _async_set_clock(self) -> None:
        """Set the clock, because the hours are of no use when it is wrong."""
        try:
            await self._client.set_clock(dt_util.as_local(dt_util.now()))
        except MowerTimeoutError:
            _LOGGER.debug("The mower did not confirm its clock")

    async def _async_read(self) -> Hours | None:
        data = self._client.data
        # A reply with impossible values would leave the old ones here.
        data.cut_days = data.schedule = None
        try:
            await self._client.request(Command.GET_CUT_DAYS)
            await self._client.request(Command.GET_SCHEDULE)
        except MowerTimeoutError:
            return None
        if data.cut_days is None or data.schedule is None:
            return None
        return Hours(data.cut_days, data.schedule)

    async def _async_write_intervals(self, intervals: tuple[TimeInterval, ...]) -> None:
        for index, interval in enumerate(intervals):
            await self._client.set_schedule_interval(index, interval, check=False)
