"""The mowing schedule that Home Assistant runs."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from enum import StrEnum
import logging
from typing import Any

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import DOMAIN, SIGNAL_SCHEDULES_CHANGED
from .coordinator import MowerCoordinator
from .hours import Hours, TakenHours, WorkingHours
from .mowap import Activity, StateCode
from .mowap.model import SCHEDULE_INTERVALS, TimeInterval
from .rain import RainWatch

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1

# How long a start may be delayed when the mower cannot be reached or is on its way to
# the station. It is short on purpose: somebody who switches the mower on later must not
# be surprised by the blades.
START_GRACE = timedelta(minutes=5)
# After this time a missed return is dropped, so it cannot end a later manual run.
DOCK_GRACE = timedelta(hours=1)
# When less time than this is left after rain, the mower stays in the station.
MIN_RUN = timedelta(minutes=15)
# How long a run started by hand may take, including recharging.
MANUAL_RUN = timedelta(hours=3)
# How long to wait after the working hours could not be written to the mower.
HOURS_RETRY = timedelta(minutes=5)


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
    intervals = [Interval(item["start"], item["end"]) for item in value]
    if any(interval.start >= interval.end for interval in intervals):
        raise vol.Invalid("An interval must end after it starts")
    return _join(intervals)


def _join(intervals: Iterable[Interval]) -> tuple[Interval, ...]:
    """Sort the intervals of a day and join those that touch or overlap."""
    joined: list[Interval] = []
    for interval in sorted(intervals):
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
    RAIN = "rain"
    SKIPPED = "skipped"


class Outlook(StrEnum):
    """What to expect of a start, judged by what is known now."""

    READY = "ready"
    RAINING = "raining"
    DRYING = "drying"  # it will begin later, when the grass is dry
    TOO_WET = "too_wet"  # the grass will not be dry in time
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
    last_rain: datetime | None = None
    skip: datetime | None = None
    """The start that somebody chose to skip."""
    dismissed: datetime | None = None
    """Intervals that began by then are over, although their time is not."""
    manual_start: datetime | None = None
    manual_end: datetime | None = None
    """The time that a run outside the schedule was given."""
    hours: TakenHours | None = None
    """What was written to the mower, and what to put back."""

    def as_dict(self) -> dict[str, Any]:
        """Convert to JSON types."""
        return {
            "enabled": self.enabled,
            "days": self.days_as_list(),
            "return_at": self.return_at and self.return_at.isoformat(),
            "last_time": self.last_time and self.last_time.isoformat(),
            "last_outcome": self.last_outcome,
            "last_rain": self.last_rain and self.last_rain.isoformat(),
            "skip": self.skip and self.skip.isoformat(),
            "dismissed": self.dismissed and self.dismissed.isoformat(),
            "manual_start": self.manual_start and self.manual_start.isoformat(),
            "manual_end": self.manual_end and self.manual_end.isoformat(),
            "hours": self.hours and self.hours.as_dict(),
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
            last_rain=_datetime(stored.get("last_rain")),
            skip=_datetime(stored.get("skip")),
            dismissed=_datetime(stored.get("dismissed")),
            manual_start=_datetime(stored.get("manual_start")),
            manual_end=_datetime(stored.get("manual_end")),
            hours=(hours := stored.get("hours")) and TakenHours.from_dict(hours),
        )


def _datetime(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)


@dataclass(frozen=True, slots=True)
class _DueStart:
    time: datetime
    end: datetime


@dataclass(slots=True)
class _RainBreak:
    """An interval that waits for dry grass."""

    time: datetime
    end: datetime
    started: bool  # whether the mower was already out in this interval


class MowingSchedule:
    """Starts the mower at the beginning of each interval and docks it at the end.

    Only a start time that passes while Home Assistant is running counts, or an interval
    that is added while its time is running. After a restart in the middle of an
    interval nothing is started.

    The mower gets the times of each day as its working hours. Otherwise it would refuse
    to start. Within them it may also start and return by itself.

    Rain postpones a start and brings a scheduled run home. Mowing begins or goes on
    once it is dry, if that happens within the interval.
    """

    def __init__(self, hass: HomeAssistant, coordinator: MowerCoordinator) -> None:
        self._hass = hass
        self._coordinator = coordinator
        self._store = schedule_store(hass, coordinator.config_entry.entry_id)
        self._data = ScheduleData()
        self.hours = WorkingHours(coordinator, self._async_save_hours)
        """The working hours stored in the mower."""
        self._hours_retry_at: datetime | None = None
        self._started = False
        self._due: _DueStart | None = None
        self._rain = RainWatch(hass, coordinator.config_entry.options)
        self._rain_break: _RainBreak | None = None
        self._rain_ignored = False
        self._announced: dict[str, Any] | None = None
        self._lock = asyncio.Lock()

    async def async_load(self) -> None:
        """Load the stored schedule."""
        if (stored := await self._store.async_load()) is not None:
            self._data = ScheduleData.from_dict(stored)
            self._rain.last_rain = self._data.last_rain
            self.hours.taken = self._data.hours

    @callback
    def async_run(self) -> CALLBACK_TYPE:
        """Watch the time until the returned function is called."""
        stop_ticks = async_track_time_change(self._hass, self.async_tick, second=0)
        stop_rain = self._rain.async_run(self._rain_changed)
        stop_mower = self._coordinator.async_add_listener(self._announce)

        @callback
        def stop() -> None:
            stop_ticks()
            stop_rain()
            stop_mower()

        return stop

    @callback
    def _rain_changed(self) -> None:
        if self._data.last_rain != self._rain.last_rain:
            self._data.last_rain = self._rain.last_rain
            self._store.async_delay_save(self._data.as_dict, 10)
        self._announce()

    @callback
    def _announce(self) -> None:
        """Tell the panel and the card, unless they would show the same."""
        if (status := self.as_dict()) != self._announced:
            self._announced = status
            async_dispatcher_send(self._hass, SIGNAL_SCHEDULES_CHANGED)

    async def async_prepare_manual_run(self) -> None:
        """Somebody starts the mower, so this rain no longer brings it home."""
        self._rain_ignored = self._rain.wet
        self._started = True
        self._data.dismissed = None
        if (
            self.hours.taken is None
            and not self._data.enabled
            and await self.hours.async_allow_now()
        ):
            return
        now = dt_util.now()
        self._data.manual_start = now
        self._data.manual_end = now + MANUAL_RUN
        self.hours.forget_written()
        await self._async_write_hours()

    async def async_docked_by_user(self) -> None:
        """Somebody sent the mower home. It must not go out again after charging."""
        self._data.dismissed = dt_util.now()
        self._data.manual_start = self._data.manual_end = None
        await self._async_write_hours()
        await self._async_save()

    @property
    def rain(self) -> RainWatch:
        """What is known about rain."""
        return self._rain

    @property
    def enabled(self) -> bool:
        """Whether the schedule may start the mower."""
        return self._data.enabled

    @property
    def next_start(self) -> datetime | None:
        """The next time the mower will be started."""
        return (start := self._next()) and start.time

    def _next(self) -> _DueStart | None:
        if not self._data.enabled:
            return None
        now = dt_util.now()
        # Two weeks, because the only start of the week may be skipped.
        for offset in range(15):
            date = now.date() + timedelta(days=offset)
            for interval in self._data.days[date.weekday()]:
                start = _local(date, interval.start)
                if start > now and start != self._data.skip:
                    return _DueStart(start, _local(date, interval.end))
        return None

    @property
    def _waiting(self) -> _DueStart | _RainBreak | None:
        """The interval that has begun, but still waits for the mower to go out."""
        return self._rain_break or self._due

    @property
    def skipped(self) -> datetime | None:
        """The start that will be left out."""
        if (skip := self._data.skip) is None:
            return None
        waiting = self._waiting
        if skip > dt_util.now() or (waiting and waiting.time == skip):
            return skip
        return None

    async def async_set_skip(self, skip: bool) -> None:
        """Leave out one start, the waiting or the next one, or take that back."""
        if not skip:
            self._data.skip = None
        elif self.skipped is None:
            if (start := self._waiting or self._next()) is None:
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="nothing_to_skip"
                )
            self._data.skip = start.time
        await self._async_save()

    def _outlook(self, start: _DueStart | _RainBreak) -> Outlook:
        dry_at = self._rain.dry_at
        if not self._coordinator.last_update_success:
            return Outlook.NO_CONTACT
        if self._coordinator.data.activity is Activity.ERROR:
            return Outlook.MOWER_ERROR
        if self._rain.raining:
            return Outlook.RAINING
        if dry_at and dry_at > start.time:
            too_late = dry_at + MIN_RUN > start.end
            return Outlook.TOO_WET if too_late else Outlook.DRYING
        return Outlook.READY

    def as_dict(self) -> dict[str, Any]:
        """Return the schedule and its status for the panel."""
        upcoming = self._next()
        waiting = self._waiting
        skipped = self.skipped
        dry_at = self._rain.dry_at
        return {
            "enabled": self._data.enabled,
            "days": self._data.days_as_list(),
            "next_start": upcoming and upcoming.time.isoformat(),
            "next_outlook": upcoming and self._outlook(upcoming),
            "waiting_since": waiting and waiting.time.isoformat(),
            "waiting_outlook": waiting and self._outlook(waiting),
            "skipped": skipped and skipped.isoformat(),
            "last_time": self._data.last_time and self._data.last_time.isoformat(),
            "last_outcome": self._data.last_outcome,
            "raining": self._rain.raining,
            "dry_at": dry_at and dry_at.isoformat(),
            "rain": self._rain.configured
            and {"state": self._rain.state, "sources": self._rain.sources()},
        }

    async def async_set_enabled(self, enabled: bool) -> None:
        """Turn the schedule on or off. A run that has begun still ends on time."""
        was_planned = self._current()
        self._data.enabled = enabled
        self._begin_if_new(was_planned)
        if not enabled:
            if self._data.return_at:
                self._data.manual_start = dt_util.now()
                self._data.manual_end = self._data.return_at
            self._due = None
            self._rain_break = None
            self._data.skip = None
        await self._async_save()

    async def async_set_days(self, days: list[tuple[Interval, ...]]) -> None:
        """Replace the intervals."""
        was_planned = self._current()
        self._data.days = days
        self._due = None
        if self._data.return_at and (planned := self._current()):
            self._data.return_at = planned.end
        if self._rain_break:
            now = dt_util.now()
            self._rain_break.end = next(
                (
                    end
                    for interval in days[now.weekday()]
                    if _local(now.date(), interval.start)
                    <= now
                    < (end := _local(now.date(), interval.end))
                ),
                now,
            )
        if (skip := self.skipped) and skip > dt_util.now():
            start = skip.astimezone(dt_util.get_default_time_zone())
            if all(i.start != start.time() for i in days[start.weekday()]):
                self._data.skip = None
        self._begin_if_new(was_planned)
        await self._async_save()

    def _current(self) -> _DueStart | None:
        """The interval of the schedule that is running now."""
        now = dt_util.as_local(dt_util.now())
        if self._data.enabled:
            for interval in self._data.days[now.weekday()]:
                start = _local(now.date(), interval.start)
                end = _local(now.date(), interval.end)
                if start <= now < end:
                    return _DueStart(start, end)
        return None

    def _begin_if_new(self, was_planned: _DueStart | None) -> None:
        """Start the mower if its time has just been planned."""
        if was_planned or self._rain_break or not (planned := self._current()):
            return
        self._data.dismissed = None
        self._due = _DueStart(dt_util.now(), planned.end)

    def _wanted_hours(self) -> Hours | None:
        """What the mower should have as its working hours now. None for its own."""
        now = dt_util.as_local(dt_util.now())
        today = now.date()
        wanted: list[Interval] = []
        # No hours while it is wet, or the mower would go out by itself.
        if self._data.enabled and not self._rain.wet:
            for interval in self._data.days[now.weekday()]:
                start = _local(today, interval.start)
                dismissed = self._data.dismissed
                if start != self._data.skip and not (dismissed and start <= dismissed):
                    wanted.append(interval)
        manual_start, manual_end = self._data.manual_start, self._data.manual_end
        if manual_start and manual_end and now < manual_end:
            manual_start = dt_util.as_local(manual_start)
            if manual_start.date() == today:
                manual_end = dt_util.as_local(manual_end)
                last = time(23, 59)
                end = _minute(manual_end) if manual_end.date() == today else last
                if (start := _minute(manual_start)) < end:
                    wanted.append(Interval(start, end))
        if not wanted:
            return Hours() if self._data.enabled else None
        intervals = _join(wanted)
        if len(intervals) > SCHEDULE_INTERVALS:  # the rest follows when these are over
            intervals = tuple(i for i in intervals if i.end > now.time())
        return Hours(
            frozenset({now.weekday()}) if intervals else frozenset(),
            tuple(TimeInterval(i.start, i.end) for i in intervals[:SCHEDULE_INTERVALS]),
        )

    async def _async_write_hours(self) -> None:
        """Write the hours. If that fails, the mower may refuse the next command."""
        try:
            await self.hours.async_write(self._wanted_hours)
        except HomeAssistantError as err:
            if self._hours_retry_at is None:
                _LOGGER.warning("Cannot write working hours to the mower: %r", err)
            self._hours_retry_at = dt_util.now() + HOURS_RETRY
        else:
            self._hours_retry_at = None

    async def _async_keep_hours(self, now: datetime) -> None:
        if not self._coordinator.last_update_success:
            return
        if self._hours_retry_at and now < self._hours_retry_at:
            return
        if not self.hours.is_written(self._wanted_hours()):
            await self._async_write_hours()

    async def _async_save_hours(self) -> None:
        self._data.hours = self.hours.taken
        await self._store.async_save(self._data.as_dict())

    async def _async_save(self) -> None:
        await self._store.async_save(self._data.as_dict())
        self._announce()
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
                    self._due = _DueStart(_local(now.date(), interval.start), end)
        if self._lock.locked():  # still waiting for the mower, the next tick follows
            return
        async with self._lock:
            if (end := self._data.manual_end) and now >= end:
                self._data.manual_start = self._data.manual_end = None
            await self._async_return(now)
            await self._async_follow_rain(now)
            self._follow_mower()
            await self._async_start(now)
            await self._async_keep_hours(now)
            await self._async_check_refusal()
        self._announce()

    async def _async_check_refusal(self) -> None:
        """Look into a start that the mower refused, once for each start."""
        if not self._started or not self._coordinator.last_update_success:
            return
        self._started = False
        if self._coordinator.data.state is StateCode.SPARE_TIME:
            await self.hours.async_explain_refusal()

    def _follow_mower(self) -> None:
        """Treat a run that the mower began by itself like one started from here."""
        if (
            self._data.return_at is None
            and self._coordinator.last_update_success
            and self._coordinator.data.activity is Activity.MOWING
            and not self._data.manual_end
            and not self._rain.wet
            and (planned := self._current())
        ):
            self._data.return_at = planned.end
            self._store.async_delay_save(self._data.as_dict, 10)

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

    async def _async_follow_rain(self, now: datetime) -> None:
        """Interrupt mowing while it is wet and go on when it is dry."""
        if self._rain.wet:
            if (due := self._due) and due.time != self._data.skip:
                self._rain_break = _RainBreak(due.time, due.end, started=False)
                self._due = None
            elif (
                self._data.enabled
                and not self._rain_ignored
                and (end := self._data.return_at)
                and self._coordinator.last_update_success
                and self._coordinator.data.activity is Activity.MOWING
            ):
                try:
                    await self._coordinator.async_execute(
                        self._coordinator.client.dock()
                    )
                except HomeAssistantError as err:
                    _LOGGER.warning("Return because of rain failed: %s", err)
                    return
                if self._data.enabled:
                    self._rain_break = _RainBreak(now, end, started=True)
                self._data.return_at = None
                await self._async_save()
        else:
            self._rain_ignored = False
        if (rain_break := self._rain_break) is None:
            return
        if now + MIN_RUN > rain_break.end:
            self._rain_break = None
            self._data.dismissed = now
            if not rain_break.started:
                self._data.last_time = rain_break.time
                self._data.last_outcome = Outcome.RAIN
                await self._async_save()
        elif not self._rain.wet:
            self._rain_break = None
            if rain_break.time != self._data.skip:
                self._due = _DueStart(now, rain_break.end)
            elif not rain_break.started:
                self._data.dismissed = now
                self._data.last_time = rain_break.time
                self._data.last_outcome = Outcome.SKIPPED
                await self._async_save()

    async def _async_start(self, now: datetime) -> None:
        if (due := self._due) is None:
            return
        if due.time == self._data.skip:
            outcome: Outcome | None = Outcome.SKIPPED
            self._data.skip = None
            self._data.dismissed = now
        else:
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
        await self._async_write_hours()
        try:
            await self._coordinator.async_execute(self._coordinator.client.start())
        except HomeAssistantError as err:
            _LOGGER.warning("Scheduled start failed: %s", err)
            return None
        self._started = True
        return Outcome.STARTED


def schedule_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Return the storage of one mower's schedule."""
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}")


def _minute(at: datetime) -> time:
    return time(at.hour, at.minute)


def _local(date: Any, at: time) -> datetime:
    return datetime.combine(date, at, dt_util.get_default_time_zone())
