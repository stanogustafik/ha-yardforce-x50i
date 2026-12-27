"""Whether rain keeps the schedule from mowing."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any

from homeassistant.components.sensor import ATTR_STATE_CLASS, SensorStateClass
from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
    split_entity_id,
)
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from .const import CONF_DRYING_TIME, CONF_RAIN_SENSOR, CONF_WEATHER

WET_WEATHER = {
    "hail",
    "lightning-rainy",
    "pouring",
    "rainy",
    "snowy",
    "snowy-rainy",
}


class RainState(StrEnum):
    """What the schedule makes of the chosen entities."""

    DRY = "dry"
    RAINING = "raining"
    DRYING = "drying"


class RainWatch:
    """Follows a rain sensor and a weather entity.

    An entity that is missing or unavailable counts as dry, so that it cannot stop
    the schedule for good.
    """

    def __init__(self, hass: HomeAssistant, options: Mapping[str, Any]) -> None:
        self._hass = hass
        self._entities = [
            options[key] for key in (CONF_RAIN_SENSOR, CONF_WEATHER) if options.get(key)
        ]
        self._drying_time = timedelta(minutes=options.get(CONF_DRYING_TIME, 0))
        self.last_rain: datetime | None = None
        """When it last rained. While it rains, when that was last noticed."""

    @property
    def raining(self) -> bool:
        """Whether it rains now."""
        return any(_is_wet(self._hass.states.get(entity)) for entity in self._entities)

    @property
    def dry_at(self) -> datetime | None:
        """When the grass will be dry. None while it rains or without recent rain."""
        if not self._entities or self.last_rain is None or self.raining:
            return None
        dry_at = self.last_rain + self._drying_time
        return dry_at if dry_at > dt_util.now() else None

    @property
    def configured(self) -> bool:
        """Whether any entity was chosen."""
        return bool(self._entities)

    @property
    def state(self) -> RainState | None:
        """What is known. None if no entity reports anything."""
        if self.raining:
            return RainState.RAINING
        if self.dry_at:
            return RainState.DRYING
        if any(source["available"] for source in self.sources()):
            return RainState.DRY
        return None

    def sources(self) -> list[dict[str, Any]]:
        """Return what the chosen entities report."""
        return [
            {
                "entity_id": entity,
                "state": state.state if state else None,
                "available": state is not None
                and state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN),
            }
            for entity in self._entities
            for state in (self._hass.states.get(entity),)
        ]

    @property
    def wet(self) -> bool:
        """Whether the schedule has to wait."""
        return self.raining or self.dry_at is not None

    @callback
    def async_run(self, on_change: Callable[[], None]) -> CALLBACK_TYPE:
        """Follow the entities until the returned function is called."""

        @callback
        def changed(event: Event[EventStateChangedData]) -> None:
            old, new = event.data["old_state"], event.data["new_state"]
            if _is_wet(old) or _is_wet(new) or _has_risen(old, new):
                self.last_rain = dt_util.now()
            on_change()

        if self.raining:
            self.last_rain = dt_util.now()
        if not self._entities:
            return lambda: None
        return async_track_state_change_event(self._hass, self._entities, changed)


def _is_wet(state: State | None) -> bool:
    if state is None:
        return False
    match split_entity_id(state.entity_id)[0]:
        case "weather":
            return state.state in WET_WEATHER
        case "binary_sensor":
            return state.state == STATE_ON
    return not _is_total(state) and (_number(state) or 0) > 0


def _is_total(state: State) -> bool:
    """Whether a sensor adds up the rain, for example since midnight."""
    return state.attributes.get(ATTR_STATE_CLASS) in (
        SensorStateClass.TOTAL,
        SensorStateClass.TOTAL_INCREASING,
    )


def _has_risen(old: State | None, new: State | None) -> bool:
    if old is None or new is None or not _is_total(new):
        return False
    before, after = _number(old), _number(new)
    return before is not None and after is not None and after > before


def _number(state: State) -> float | None:
    try:
        return float(state.state)
    except ValueError:
        return None
