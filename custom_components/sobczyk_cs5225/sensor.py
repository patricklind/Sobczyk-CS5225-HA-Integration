"""Sensors for the Sobczyk CS5225 integration."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components import bluetooth
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.util import dt as dt_util

from .cooking import CookingTracker
from .coordinator import SobczykConfigEntry, ThermometerCoordinator
from .entity import CookingEntity, ThermometerEntity
from .models import BatteryLevel
from .protocol import base_battery_level, probe_battery_level

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class ThermometerSensorDescription(SensorEntityDescription):
    """Describe a sensor of the thermometer."""

    value_fn: Callable[[ThermometerCoordinator], StateType | datetime]
    available_fn: Callable[[ThermometerCoordinator], bool]


@dataclass(frozen=True, kw_only=True)
class CookingSensorDescription(SensorEntityDescription):
    """Describe a sensor of the cooking helper."""

    value_fn: Callable[[CookingTracker, datetime], StateType]


def _alarm_temperature(coordinator: ThermometerCoordinator) -> int | None:
    probe = coordinator.data.probe
    return probe.alarm_temperature if probe else None


def _probe_battery(coordinator: ThermometerCoordinator) -> BatteryLevel | None:
    probe = coordinator.data.probe
    return probe_battery_level(probe.battery_raw) if probe else None


def _base_battery(coordinator: ThermometerCoordinator) -> BatteryLevel | None:
    base = coordinator.data.base
    return base_battery_level(base.battery_raw) if base else None


def _signal_strength(coordinator: ThermometerCoordinator) -> int | None:
    service_info = bluetooth.async_last_service_info(
        coordinator.hass, coordinator.address, connectable=False
    )
    return service_info.rssi if service_info else None


def _minutes(value: float | None) -> int | None:
    return None if value is None else round(value / 60)


THERMOMETER_SENSORS: tuple[ThermometerSensorDescription, ...] = (
    ThermometerSensorDescription(
        key="temperature",
        translation_key="meat_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=0,
        value_fn=lambda coordinator: coordinator.data.temperature,
        available_fn=lambda coordinator: coordinator.probe_fresh,
    ),
    ThermometerSensorDescription(
        key="alarm_temperature",
        translation_key="alarm_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=0,
        value_fn=_alarm_temperature,
        available_fn=lambda coordinator: coordinator.probe_fresh,
    ),
    ThermometerSensorDescription(
        key="probe_battery",
        translation_key="probe_battery",
        device_class=SensorDeviceClass.ENUM,
        options=list(BatteryLevel),
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_probe_battery,
        available_fn=lambda coordinator: coordinator.probe_fresh,
    ),
    ThermometerSensorDescription(
        key="base_battery",
        translation_key="base_battery",
        device_class=SensorDeviceClass.ENUM,
        options=list(BatteryLevel),
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_base_battery,
        available_fn=lambda coordinator: coordinator.base_fresh,
    ),
    ThermometerSensorDescription(
        key="last_communication",
        translation_key="last_communication",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda coordinator: coordinator.data.last_communication,
        available_fn=lambda _: True,
    ),
    ThermometerSensorDescription(
        key="signal_strength",
        translation_key="advertisement_signal_strength",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=_signal_strength,
        available_fn=lambda _: True,
    ),
)

COOKING_SENSORS: tuple[CookingSensorDescription, ...] = (
    CookingSensorDescription(
        key="duration",
        translation_key="cooking_duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda tracker, now: _minutes(
            duration.total_seconds() if (duration := tracker.duration(now)) else None
        ),
    ),
    CookingSensorDescription(
        key="remaining",
        translation_key="cooking_remaining",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda tracker, now: _minutes(
            None
            if (remaining := tracker.remaining(now)) is None
            else remaining.total_seconds()
        ),
    ),
    CookingSensorDescription(
        key="progress",
        translation_key="cooking_progress",
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda tracker, _: tracker.progress,
    ),
    CookingSensorDescription(
        key="rate",
        translation_key="temperature_rate",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="°C/min",
        suggested_display_precision=1,
        value_fn=lambda tracker, now: tracker.rate(now),
    ),
    CookingSensorDescription(
        key="minimum",
        translation_key="session_minimum",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=0,
        value_fn=lambda tracker, _: tracker.minimum,
    ),
    CookingSensorDescription(
        key="maximum",
        translation_key="session_maximum",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=0,
        value_fn=lambda tracker, _: tracker.maximum,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SobczykConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    runtime = entry.runtime_data
    async_add_entities(
        ThermometerSensor(runtime.thermometer, description)
        for description in THERMOMETER_SENSORS
    )
    if (cooking := runtime.cooking) is not None:
        async_add_entities(
            CookingSensor(cooking, description) for description in COOKING_SENSORS
        )


class ThermometerSensor(ThermometerEntity, SensorEntity):
    """A value reported by the thermometer."""

    entity_description: ThermometerSensorDescription

    @property
    def available(self) -> bool:
        """Return whether the value is current."""
        return self.entity_description.available_fn(self.coordinator)

    @property
    def native_value(self) -> StateType | datetime:
        """Return the value."""
        return self.entity_description.value_fn(self.coordinator)


class CookingSensor(CookingEntity, SensorEntity):
    """A value calculated by Home Assistant."""

    entity_description: CookingSensorDescription

    @property
    def native_value(self) -> StateType:
        """Return the value."""
        return self.entity_description.value_fn(self.coordinator.data, dt_util.utcnow())
