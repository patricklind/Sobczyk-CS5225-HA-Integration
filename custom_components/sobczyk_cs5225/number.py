"""Numbers for the Sobczyk CS5225 integration."""

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .cooking import TARGET_MAX, TARGET_MIN
from .coordinator import SobczykConfigEntry
from .entity import CookingEntity, ThermometerEntity
from .protocol import ALARM_MAX, ALARM_MIN

PARALLEL_UPDATES = 0

BASE_ALARM = NumberEntityDescription(
    key="base_alarm",
    translation_key="base_alarm",
    device_class=NumberDeviceClass.TEMPERATURE,
    native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    native_min_value=ALARM_MIN,
    native_max_value=ALARM_MAX,
    native_step=1,
    mode=NumberMode.BOX,
)
COOKING_TARGET = NumberEntityDescription(
    key="target",
    translation_key="cooking_target",
    device_class=NumberDeviceClass.TEMPERATURE,
    native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    native_min_value=TARGET_MIN,
    native_max_value=TARGET_MAX,
    native_step=1,
    mode=NumberMode.BOX,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SobczykConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the numbers."""
    runtime = entry.runtime_data
    async_add_entities([BaseAlarmNumber(runtime.thermometer, BASE_ALARM)])
    if runtime.cooking is not None:
        async_add_entities([CookingTargetNumber(runtime.cooking, COOKING_TARGET)])


class BaseAlarmNumber(ThermometerEntity, NumberEntity):
    """The alarm temperature on the base. Changing it sends a command."""

    @property
    def available(self) -> bool:
        """Return whether the thermometer can be told."""
        return self.coordinator.probe_fresh

    @property
    def native_value(self) -> float | None:
        """Return the alarm temperature that the base reports."""
        probe = self.coordinator.data.probe
        return None if probe is None else probe.alarm_temperature

    async def async_set_native_value(self, value: float) -> None:
        """Set the alarm on the base."""
        await self.coordinator.async_set_alarm_temperature(round(value))


class CookingTargetNumber(CookingEntity, NumberEntity):
    """The target of the cooking helper, which also sets the alarm on the base."""

    @property
    def native_value(self) -> float | None:
        """Return the target."""
        return self.coordinator.data.target

    async def async_set_native_value(self, value: float) -> None:
        """Set a custom target."""
        await self.coordinator.async_set_target(
            lambda tracker: tracker.set_target(value)
        )
