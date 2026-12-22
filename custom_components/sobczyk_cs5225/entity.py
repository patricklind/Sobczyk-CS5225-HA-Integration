"""Base entities for the Sobczyk CS5225 integration."""

from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import (
    CONNECTION_BLUETOOTH,
    DeviceEntryType,
    DeviceInfo,
)
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import CookingCoordinator, SobczykConfigEntry, ThermometerCoordinator


def thermometer_identifier(entry: SobczykConfigEntry) -> tuple[str, str]:
    """Return the device identifier of the thermometer."""
    return (DOMAIN, entry.data[CONF_ADDRESS])


def cooking_identifier(entry: SobczykConfigEntry) -> tuple[str, str]:
    """Return the device identifier of the cooking helper."""
    return (DOMAIN, f"{entry.data[CONF_ADDRESS]}_cooking")


def register_thermometer(hass: HomeAssistant, entry: SobczykConfigEntry) -> None:
    """Register the thermometer, so the cooking helper can refer to it."""
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        connections={(CONNECTION_BLUETOOTH, entry.data[CONF_ADDRESS])},
        identifiers={thermometer_identifier(entry)},
        manufacturer=MANUFACTURER,
        model=MODEL,
        name=entry.title,
    )


class ThermometerEntity(CoordinatorEntity[ThermometerCoordinator]):
    """An entity reported by the physical thermometer or its connection."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: ThermometerCoordinator, description: EntityDescription
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.address}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={thermometer_identifier(coordinator.config_entry)}
        )


class CookingEntity(CoordinatorEntity[CookingCoordinator]):
    """An entity calculated by Home Assistant, on its own service device."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: CookingCoordinator, description: EntityDescription
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self.entity_description = description
        self._attr_unique_id = f"{entry.data[CONF_ADDRESS]}_cooking_{description.key}"
        device_info = DeviceInfo(
            entry_type=DeviceEntryType.SERVICE,
            identifiers={cooking_identifier(entry)},
            translation_key="cooking",
            translation_placeholders={"name": entry.title},
        )
        thermometer = dr.async_get(coordinator.hass).async_get_device(
            identifiers={thermometer_identifier(entry)}
        )
        if thermometer is not None:
            device_info["via_device_id"] = thermometer.id
        self._attr_device_info = device_info

    @property
    def available(self) -> bool:
        """Return True: the helper works without a connection."""
        return True
