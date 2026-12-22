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
from .entity import CookingEntity

PARALLEL_UPDATES = 0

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
    """Set up the cooking target."""
    if (cooking := entry.runtime_data.cooking) is not None:
        async_add_entities([CookingTargetNumber(cooking, COOKING_TARGET)])


class CookingTargetNumber(CookingEntity, NumberEntity):
    """The target used by the cooking helper, not sent to the thermometer."""

    @property
    def native_value(self) -> float | None:
        """Return the target."""
        return self.coordinator.data.target

    async def async_set_native_value(self, value: float) -> None:
        """Set a custom target."""
        self.coordinator.async_apply(lambda tracker: tracker.set_target(value))
