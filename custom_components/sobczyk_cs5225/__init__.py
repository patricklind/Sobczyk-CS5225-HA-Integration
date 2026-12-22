"""The Sobczyk CS5225 Bluetooth meat thermometer integration."""

from homeassistant.components.bluetooth import async_scanner_count
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .const import CONF_COOKING_ENABLED, DEFAULT_COOKING_ENABLED, DOMAIN
from .coordinator import (
    CookingCoordinator,
    SobczykConfigEntry,
    SobczykRuntimeData,
    ThermometerCoordinator,
)
from .entity import cooking_unique_id, register_thermometer
from .store import EntryStore

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


async def async_setup_entry(hass: HomeAssistant, entry: SobczykConfigEntry) -> bool:
    """Set up a thermometer.

    Setup succeeds while the thermometer is switched off; it is normally only on
    during cooking, and it is connected to as soon as it is heard.
    """
    if not async_scanner_count(hass, connectable=True):
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN, translation_key="no_connectable_adapter"
        )

    store = EntryStore(hass, entry.entry_id)
    await store.async_load()

    register_thermometer(hass, entry)
    _remove_old_alarm_sensor(hass, entry)
    thermometer = ThermometerCoordinator(hass, entry, store)
    cooking: CookingCoordinator | None = None
    if entry.options.get(CONF_COOKING_ENABLED, DEFAULT_COOKING_ENABLED):
        cooking = CookingCoordinator(hass, entry, thermometer, store)
    else:
        _remove_cooking_entities(hass, entry)
    entry.runtime_data = SobczykRuntimeData(thermometer, cooking)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _remove_old_cooking_device(hass, entry)

    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    entry.async_on_unload(store.async_save)
    if cooking is not None:
        cooking.async_start()
    thermometer.async_start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SobczykConfigEntry) -> bool:
    """Unload a thermometer. The connection task ends with the entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: SobczykConfigEntry) -> None:
    """Delete stored state together with the entry."""
    await EntryStore(hass, entry.entry_id).async_remove()


async def _async_options_updated(
    hass: HomeAssistant, entry: SobczykConfigEntry
) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


def _remove_cooking_entities(hass: HomeAssistant, entry: SobczykConfigEntry) -> None:
    """Remove the cooking helper after it was turned off in the options."""
    registry = er.async_get(hass)
    prefix = cooking_unique_id(entry, "")
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.unique_id.startswith(prefix):
            registry.async_remove(entity.entity_id)


def _remove_old_alarm_sensor(hass: HomeAssistant, entry: SobczykConfigEntry) -> None:
    """Remove the sensor of 0.1.0-alpha.1 that showed the same as the alarm number."""
    registry = er.async_get(hass)
    if entity_id := registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.data[CONF_ADDRESS]}_alarm_temperature"
    ):
        registry.async_remove(entity_id)


def _remove_old_cooking_device(hass: HomeAssistant, entry: SobczykConfigEntry) -> None:
    """Remove the separate cooking device made by versions before the first release.

    Its entities have moved to the thermometer when the platforms are set up.
    """
    registry = dr.async_get(hass)
    identifier = (DOMAIN, f"{entry.data[CONF_ADDRESS]}_cooking")
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        if identifier in device.identifiers:
            registry.async_remove_device(device.id)
