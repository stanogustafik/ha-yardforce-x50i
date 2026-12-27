"""The mowing schedule that Home Assistant runs."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from enum import StrEnum
import logging
from typing import Any

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import DOMAIN
from .coordinator import MowerCoordinator
from .mowap import Activity

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1

# How long a start may be delayed when the mower cannot be reached or is on its way to
# the station. It is short on purpose: somebody who switches the mower on later must not
# be surprised by the blades.
START_GRACE = timedelta(minutes=5)
# After this time a missed return is dropped, so it cannot end a later manual run.
DOCK_GRACE = timedelta(hours=1)


def _time(value: Any) -> time:
    try:
        return datetime.strptime(value, "%H:%M").time()
    except (TypeError, ValueError) as err:
        raise vol.Invalid("Expected a time as HH:MM") from err


@dataclass(frozen=True, order=True, slots=True)
class Interval:
    """Time from start to end within one day."""

    start: time
    end: time


def _day(value: list[dict[str, time]]) -> tuple[Interval, ...]:
    """Sort the intervals of a day and join those that touch or overlap."""
    joined: list[Interval] = []
    for interval in sorted(Interval(item["start"], item["end"]) for item in value):
        if interval.start >= interval.end:
            raise vol.Invalid("An interval must end after it starts")
        if joined and interval.start <= joined[-1].end:
            last = joined.pop()
            interval = Interval(last.start, max(last.end, interval.end))
        joined.append(interval)
    return tuple(joined)


DAYS_SCHEMA = vol.Schema(
    vol.All(
        [
            vol.All(
                [{vol.Required("start"): _time, vol.Required("end"): _time}],
                _day,
            )
        ],
        vol.Length(min=7, max=7),
    )
)
"""Seven days starting with Monday, each a list of intervals."""


class Outcome(StrEnum):
    """What became of the last scheduled start."""

    STARTED = "started"
    ALREADY_MOWING = "already_mowing"
    MOWER_ERROR = "mower_error"
    NO_CONTACT = "no_contact"


@dataclass(slots=True)
class ScheduleData:
    """Everything that is stored."""

    enabled: bool = False
    days: list[tuple[Interval, ...]] = field(default_factory=lambda: [()] * 7)
    # Set while the mower is out because of the schedule.
    return_at: datetime | None = None
    last_time: datetime | None = None
    last_outcome: Outcome | None = None

    def as_dict(self) -> dict[str, Any]:
        """Convert to JSON types."""
        return {
            "enabled": self.enabled,
            "days": self.days_as_list(),
            "return_at": self.return_at and self.return_at.isoformat(),
            "last_time": self.last_time and self.last_time.isoformat(),
            "last_outcome": self.last_outcome,
        }

    def days_as_list(self) -> list[list[dict[str, str]]]:
        """Convert the days to the format of `DAYS_SCHEMA`."""
        return [
            [{"start": f"{i.start:%H:%M}", "end": f"{i.end:%H:%M}"} for i in day]
            for day in self.days
        ]

    @classmethod
    def from_dict(cls, stored: dict[str, Any]) -> ScheduleData:
        """Read what `as_dict` returned."""
        return cls(
            enabled=stored["enabled"],
            days=DAYS_SCHEMA(stored["days"]),
            return_at=_datetime(stored["return_at"]),
            last_time=_datetime(stored["last_time"]),
            last_outcome=stored["last_outcome"] and Outcome(stored["last_outcome"]),
        )


def _datetime(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)


@dataclass(frozen=True, slots=True)
class _DueStart:
    time: datetime
    end: datetime


class MowingSchedule:
    """Starts the mower at the beginning of each interval and docks it at the end.

    Only a start time that passes while Home Assistant is running counts. After a
    restart in the middle of an interval nothing is started.
    """

    def __init__(self, hass: HomeAssistant, coordinator: MowerCoordinator) -> None:
        self._hass = hass
        self._coordinator = coordinator
        self._store = schedule_store(hass, coordinator.config_entry.entry_id)
        self._data = ScheduleData()
        self._due: _DueStart | None = None
        self._lock = asyncio.Lock()

    async def async_load(self) -> None:
        """Load the stored schedule."""
        if (stored := await self._store.async_load()) is not None:
            self._data = ScheduleData.from_dict(stored)

    @callback
    def async_run(self) -> CALLBACK_TYPE:
        """Watch the time until the returned function is called."""
        return async_track_time_change(self._hass, self.async_tick, second=0)

    @property
    def enabled(self) -> bool:
        """Whether the schedule may start the mower."""
        return self._data.enabled

    @property
    def next_start(self) -> datetime | None:
        """The next time the mower will be started."""
        now = dt_util.now()
        planned = self.planned(now, now + timedelta(days=8))
        return next((start for start, _ in planned if start > now), None)

    def planned(
        self, begin: datetime, end: datetime
    ) -> Iterator[tuple[datetime, datetime]]:
        """Yield the intervals that overlap a time range. None while turned off."""
        if not self._data.enabled:
            return
        begin, end = dt_util.as_local(begin), dt_util.as_local(end)
        date = begin.date()
        while date <= end.date():
            for interval in self._data.days[date.weekday()]:
                start, stop = _local(date, interval.start), _local(date, interval.end)
                if start < end and stop > begin:
                    yield start, stop
            date += timedelta(days=1)

    def as_dict(self) -> dict[str, Any]:
        """Return the schedule and its status for the panel."""
        next_start = self.next_start
        return {
            "enabled": self._data.enabled,
            "days": self._data.days_as_list(),
            "next_start": next_start and next_start.isoformat(),
            "last_time": self._data.last_time and self._data.last_time.isoformat(),
            "last_outcome": self._data.last_outcome,
        }

    async def async_set_enabled(self, enabled: bool) -> None:
        """Turn the schedule on or off. A run that has begun still ends on time."""
        self._data.enabled = enabled
        if not enabled:
            self._due = None
        await self._async_save()

    async def async_set_days(self, days: list[tuple[Interval, ...]]) -> None:
        """Replace the intervals."""
        self._data.days = days
        self._due = None
        await self._async_save()

    async def _async_save(self) -> None:
        await self._store.async_save(self._data.as_dict())
        self._coordinator.async_update_listeners()

    async def async_tick(self, now: datetime) -> None:
        """Do what is due. Runs at the beginning of every minute."""
        now = dt_util.as_local(now)
        if self._data.enabled:
            for interval in self._data.days[now.weekday()]:
                if (interval.start.hour, interval.start.minute) == (
                    now.hour,
                    now.minute,
                ):
                    end = _local(now.date(), interval.end)
                    self._due = _DueStart(now, end)
        if self._lock.locked():  # still waiting for the mower, the next tick follows
            return
        async with self._lock:
            await self._async_return(now)
            await self._async_start(now)

    async def _async_return(self, now: datetime) -> None:
        if (return_at := self._data.return_at) is None or now < return_at:
            return
        if self._coordinator.last_update_success:
            if self._coordinator.data.activity in (Activity.MOWING, None):
                try:
                    await self._coordinator.async_execute(
                        self._coordinator.client.dock()
                    )
                except HomeAssistantError as err:
                    _LOGGER.warning("Scheduled return failed: %s", err)
                    if now < return_at + DOCK_GRACE:
                        return
            # Otherwise it is back already, or somebody paused or lifted it.
        elif now < return_at + DOCK_GRACE:
            return
        self._data.return_at = None
        await self._async_save()

    async def _async_start(self, now: datetime) -> None:
        if (due := self._due) is None:
            return
        outcome = await self._async_try_start(due)
        if self._due is not due:  # the schedule was changed in the meantime
            return
        if outcome is None:
            if now < due.time + START_GRACE:
                return
            outcome = Outcome.NO_CONTACT
        self._due = None
        self._data.last_time = due.time
        self._data.last_outcome = outcome
        if outcome in (Outcome.MOWER_ERROR, Outcome.NO_CONTACT):
            _LOGGER.warning("Scheduled mowing did not start: %s", outcome)
        await self._async_save()

    async def _async_try_start(self, due: _DueStart) -> Outcome | None:
        """Start the mower. Returns None if it is worth trying again."""
        if not self._coordinator.last_update_success:
            return None
        match self._coordinator.data.activity:
            case Activity.ERROR:
                return Outcome.MOWER_ERROR
            case Activity.RETURNING | None:
                return None
            case Activity.MOWING:
                self._data.return_at = due.end
                return Outcome.ALREADY_MOWING
        # Stored before the command, because a lost reply or a restart must not leave
        # the mower out after the interval.
        self._data.return_at = due.end
        await self._async_save()
        try:
            await self._coordinator.async_execute(self._coordinator.client.start())
        except HomeAssistantError as err:
            _LOGGER.warning("Scheduled start failed: %s", err)
            return None
        return Outcome.STARTED


def schedule_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Return the storage of one mower's schedule."""
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}")


def _local(date: Any, at: time) -> datetime:
    return datetime.combine(date, at, dt_util.get_default_time_zone())
