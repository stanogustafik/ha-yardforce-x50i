"""Battery, detailed state, last fault and next scheduled start."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import IntEnum
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .const import SIGNAL_SCHEDULES_CHANGED
from .coordinator import MowerConfigEntry, MowerCoordinator, MowerRuntimeData
from .entity import MowerEntity
from .mowap import ErrorCode, MowerData, StateCode
from .rain import RainState

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class MowerSensorDescription(SensorEntityDescription):
    """A sensor and where its value comes from."""

    value: Callable[[MowerData], StateType]


def _options(codes: type[IntEnum]) -> list[str]:
    return [code.name.lower() for code in codes]


def _name(code: IntEnum | None) -> str | None:
    return None if code is None else code.name.lower()


SENSORS = (
    MowerSensorDescription(
        key="battery",
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda data: data.battery_level,
    ),
    MowerSensorDescription(
        key="state",
        translation_key="state",
        device_class=SensorDeviceClass.ENUM,
        options=_options(StateCode),
        value=lambda data: _name(data.state),
    ),
    MowerSensorDescription(
        # The mower only announces faults, so the value stays after the fault is gone.
        key="last_fault",
        translation_key="last_fault",
        device_class=SensorDeviceClass.ENUM,
        options=_options(ErrorCode),
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda data: _name(data.error),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MowerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors."""
    async_add_entities(
        MowerSensor(entry.runtime_data.coordinator, description)
        for description in SENSORS
    )
    async_add_entities([NextStartSensor(entry.runtime_data)])
    if entry.runtime_data.schedule.rain.configured:
        async_add_entities([RainSensor(entry.runtime_data)])


class MowerSensor(MowerEntity, SensorEntity):
    """A value reported by the mower."""

    entity_description: MowerSensorDescription

    def __init__(
        self, coordinator: MowerCoordinator, description: MowerSensorDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> StateType:
        """Return the current value."""
        return self.entity_description.value(self.coordinator.data)


class NextStartSensor(MowerEntity, SensorEntity):
    """When the schedule will start the mower next."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_translation_key = "next_start"

    def __init__(self, runtime: MowerRuntimeData) -> None:
        super().__init__(runtime.coordinator, "next_start")
        self._schedule = runtime.schedule

    @property
    def available(self) -> bool:
        """The schedule belongs to Home Assistant, so it is always available."""
        return True

    @property
    def native_value(self) -> datetime | None:
        """Return the next start, or None if nothing is planned."""
        return self._schedule.next_start


class RainSensor(MowerEntity, SensorEntity):
    """Whether the schedule takes the grass for dry."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(RainState)
    _attr_translation_key = "rain"

    def __init__(self, runtime: MowerRuntimeData) -> None:
        super().__init__(runtime.coordinator, "rain")
        self._rain = runtime.schedule.rain

    async def async_added_to_hass(self) -> None:
        """Follow the chosen entities, not only the mower."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_SCHEDULES_CHANGED, self.async_write_ha_state
            )
        )

    @property
    def available(self) -> bool:
        """Independent of the mower."""
        return True

    @property
    def native_value(self) -> RainState | None:
        """Return the state, or None if no entity reports anything."""
        return self._rain.state

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return when the grass will be dry."""
        return {"dry_at": self._rain.dry_at}
