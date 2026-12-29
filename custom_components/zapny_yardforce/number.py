"""Settings of the mower that are numbers."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import UnitOfLength, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_MODEL
from .coordinator import MowerConfigEntry
from .entity import SettingDescription, SettingEntity, async_add_settings
from .models import DEFAULT_MODEL
from .mowap import Command, MowerClient

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class SettingNumberDescription(SettingDescription[int], NumberEntityDescription):
    """A setting that is a whole number. The limits are those of the app."""


SETTINGS = (
    SettingNumberDescription(
        key="edge_width",
        translation_key="edge_width",
        device_class=NumberDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.CENTIMETERS,
        # What the app offers for the X50i, see SettingNumber for other models.
        native_min_value=10,
        native_max_value=40,
        native_step=10,
        value=lambda data: data.cut_width_cm,
        change=MowerClient.set_cut_width,
        read=Command.GET_CUT_WIDTH,
    ),
    SettingNumberDescription(
        key="ultrasonic_distance",
        translation_key="ultrasonic_distance",
        device_class=NumberDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.CENTIMETERS,
        native_min_value=30,
        native_max_value=60,
        value=lambda data: data.ultrasonic_distance_cm,
        change=MowerClient.set_ultrasonic_distance,
        read=Command.GET_ULTRASONIC_DISTANCE,
    ),
    SettingNumberDescription(
        key="rain_delay",
        translation_key="rain_delay",
        device_class=NumberDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        native_min_value=0,
        native_max_value=60000,
        mode=NumberMode.BOX,
        value=lambda data: data.rain_delay_minutes,
        change=MowerClient.set_rain_delay,
        read=Command.GET_RAIN_DELAY,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MowerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the numbers."""
    async_add_settings(entry, async_add_entities, SettingNumber, SETTINGS)


class SettingNumber(SettingEntity[int], NumberEntity):
    """A setting that is a whole number."""

    @property
    def native_max_value(self) -> float:
        """Return the largest value."""
        model = self.coordinator.config_entry.options.get(CONF_MODEL, DEFAULT_MODEL)
        if self.entity_description.key == "edge_width" and model != DEFAULT_MODEL:
            # The app offers 10 to 40 or 20 to 50 cm, as the cloud tells it. Which of
            # them other models have is unknown, so nothing is ruled out.
            return 50
        return self.entity_description.native_max_value

    @property
    def native_value(self) -> int | None:
        """Return the value the mower reports."""
        return self._value

    async def async_set_native_value(self, value: float) -> None:
        """Change the value."""
        await self._async_change(round(value))
