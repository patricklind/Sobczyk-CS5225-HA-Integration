"""Binary sensors for the Sobczyk CS5225 integration."""

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.components.binary_sensor.const import BinarySensorDeviceClass
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SobczykConfigEntry, ThermometerCoordinator
from .entity import CookingEntity, ThermometerEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class ThermometerBinarySensorDescription(BinarySensorEntityDescription):
    """Describe a binary sensor of the thermometer."""

    is_on_fn: Callable[[ThermometerCoordinator], bool | None]
    available_fn: Callable[[ThermometerCoordinator], bool]


# Entities based on status bits that have not been seen set on any hardware are
# disabled by default; see docs/PROTOCOL.md.
THERMOMETER_BINARY_SENSORS: tuple[ThermometerBinarySensorDescription, ...] = (
    ThermometerBinarySensorDescription(
        key="connected",
        translation_key="connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda coordinator: coordinator.data.connected,
        available_fn=lambda _: True,
    ),
    ThermometerBinarySensorDescription(
        key="probe_signal",
        translation_key="probe_signal",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        is_on_fn=lambda coordinator: (
            probe.has_reading if (probe := coordinator.data.probe) else None
        ),
        available_fn=lambda coordinator: coordinator.probe_fresh,
    ),
    ThermometerBinarySensorDescription(
        key="alarm_sounding",
        translation_key="alarm_sounding",
        device_class=BinarySensorDeviceClass.SOUND,
        is_on_fn=lambda coordinator: (
            base.alarm_sounding if (base := coordinator.data.base) else None
        ),
        available_fn=lambda coordinator: coordinator.base_fresh,
    ),
    ThermometerBinarySensorDescription(
        key="alarm_reached",
        translation_key="alarm_reached",
        entity_registry_enabled_default=False,
        is_on_fn=lambda coordinator: (
            probe.alarm_reached if (probe := coordinator.data.probe) else None
        ),
        available_fn=lambda coordinator: coordinator.probe_fresh,
    ),
    ThermometerBinarySensorDescription(
        key="base_timer_running",
        translation_key="base_timer_running",
        device_class=BinarySensorDeviceClass.RUNNING,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        is_on_fn=lambda coordinator: (
            base.timer_running if (base := coordinator.data.base) else None
        ),
        available_fn=lambda coordinator: coordinator.base_fresh,
    ),
    ThermometerBinarySensorDescription(
        key="probe_pairing",
        translation_key="probe_pairing",
        device_class=BinarySensorDeviceClass.RUNNING,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        is_on_fn=lambda coordinator: (
            base.pairing if (base := coordinator.data.base) else None
        ),
        available_fn=lambda coordinator: coordinator.base_fresh,
    ),
    ThermometerBinarySensorDescription(
        key="probe_battery_low",
        translation_key="probe_battery_low",
        device_class=BinarySensorDeviceClass.BATTERY,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        is_on_fn=lambda coordinator: (
            probe.battery_low if (probe := coordinator.data.probe) else None
        ),
        available_fn=lambda coordinator: coordinator.probe_fresh,
    ),
)

TARGET_REACHED = BinarySensorEntityDescription(
    key="target_reached", translation_key="cooking_target_reached"
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SobczykConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    runtime = entry.runtime_data
    async_add_entities(
        ThermometerBinarySensor(runtime.thermometer, description)
        for description in THERMOMETER_BINARY_SENSORS
    )
    if runtime.cooking is not None:
        async_add_entities([TargetReachedSensor(runtime.cooking, TARGET_REACHED)])


class ThermometerBinarySensor(ThermometerEntity, BinarySensorEntity):
    """A state reported by the thermometer."""

    entity_description: ThermometerBinarySensorDescription

    @property
    def available(self) -> bool:
        """Return whether the state is current."""
        return self.entity_description.available_fn(self.coordinator)

    @property
    def is_on(self) -> bool | None:
        """Return the state."""
        return self.entity_description.is_on_fn(self.coordinator)


class TargetReachedSensor(CookingEntity, BinarySensorEntity):
    """On once the meat has reached the cooking target in this session."""

    @property
    def is_on(self) -> bool:
        """Return the state."""
        return self.coordinator.data.target_reached
