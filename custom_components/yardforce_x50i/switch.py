"""Switches for the mowing schedule and for settings of the mower."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import MowerConfigEntry, MowerRuntimeData
from .entity import (
    MowerEntity,
    SettingDescription,
    SettingEntity,
    async_add_settings,
)
from .mowap import Command, MowerClient

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class SettingSwitchDescription(SettingDescription[bool], SwitchEntityDescription):
    """A setting that is on or off."""


SETTINGS = (
    SettingSwitchDescription(
        key="ultrasonic",
        translation_key="ultrasonic",
        value=lambda data: data.ultrasonic,
        change=MowerClient.set_ultrasonic,
        read=Command.GET_ULTRASONIC,
    ),
    SettingSwitchDescription(
        key="edge_cut",
        translation_key="edge_cut",
        value=lambda data: data.edge_cut,
        change=MowerClient.set_edge_cut,
        read=Command.GET_EDGE_CUT,
    ),
    SettingSwitchDescription(
        key="rain_sensor",
        translation_key="rain_sensor",
        value=lambda data: data.rain_sensor,
        change=MowerClient.set_rain_sensor,
        read=Command.GET_RAIN_SENSOR,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MowerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the switches."""
    async_add_entities(
        [ScheduleSwitch(entry.runtime_data), SkipSwitch(entry.runtime_data)]
    )
    async_add_settings(entry, async_add_entities, SettingSwitch, SETTINGS)


class ScheduleSwitch(MowerEntity, SwitchEntity):
    """Whether Home Assistant starts the mower by the schedule."""

    _attr_translation_key = "schedule"

    def __init__(self, runtime: MowerRuntimeData) -> None:
        super().__init__(runtime.coordinator, "schedule")
        self._schedule = runtime.schedule

    @property
    def available(self) -> bool:
        """The schedule belongs to Home Assistant, so it is always available."""
        return True

    @property
    def is_on(self) -> bool:
        """Return whether the schedule is on."""
        return self._schedule.enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the schedule on."""
        await self._schedule.async_set_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the schedule off."""
        await self._schedule.async_set_enabled(False)


class SkipSwitch(MowerEntity, SwitchEntity):
    """Whether the next scheduled start is left out. Turns itself off after it."""

    _attr_translation_key = "skip_next"

    def __init__(self, runtime: MowerRuntimeData) -> None:
        super().__init__(runtime.coordinator, "skip_next")
        self._schedule = runtime.schedule

    @property
    def available(self) -> bool:
        """The schedule belongs to Home Assistant, so it is always available."""
        return True

    @property
    def is_on(self) -> bool:
        """Return whether a start will be left out."""
        return self._schedule.skipped is not None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Leave out the next start."""
        await self._schedule.async_set_skip(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Start as planned."""
        await self._schedule.async_set_skip(False)


class SettingSwitch(SettingEntity[bool], SwitchEntity):
    """A setting that is on or off."""

    @property
    def is_on(self) -> bool | None:
        """Return whether the setting is on."""
        return self._value

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the setting on."""
        await self._async_change(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the setting off."""
        await self._async_change(False)
