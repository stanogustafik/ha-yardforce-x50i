"""Battery, detailed state and last fault."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import IntEnum

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .coordinator import MowerConfigEntry, MowerCoordinator
from .entity import MowerEntity
from .mowap import ErrorCode, MowerData, StateCode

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
        MowerSensor(entry.runtime_data, description) for description in SENSORS
    )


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
