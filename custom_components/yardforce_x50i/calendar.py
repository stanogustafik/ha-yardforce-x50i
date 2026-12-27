"""Calendar with the planned mowing, for the calendar card and the calendar page."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import MowerConfigEntry, MowerRuntimeData
from .entity import MowerEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MowerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the calendar."""
    async_add_entities([ScheduleCalendar(entry.runtime_data)])


class ScheduleCalendar(MowerEntity, CalendarEntity):
    """The mowing schedule, read only. It is empty while the schedule is off."""

    _attr_translation_key = "schedule"

    def __init__(self, runtime: MowerRuntimeData) -> None:
        super().__init__(runtime.coordinator, "calendar")
        self._schedule = runtime.schedule

    @property
    def available(self) -> bool:
        """The schedule belongs to Home Assistant, so it is always available."""
        return True

    @property
    def event(self) -> CalendarEvent | None:
        """Return the current or the next mowing."""
        now = dt_util.now()
        return next(iter(self._events(now, now + timedelta(days=8))), None)

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Return the mowing planned within a time range."""
        return self._events(start_date, end_date)

    def _events(self, begin: datetime, end: datetime) -> list[CalendarEvent]:
        # Entities have no translated texts for events, so the device names them.
        title = self.coordinator.config_entry.title
        return [
            CalendarEvent(start=start, end=stop, summary=title)
            for start, stop in self._schedule.planned(begin, end)
        ]
