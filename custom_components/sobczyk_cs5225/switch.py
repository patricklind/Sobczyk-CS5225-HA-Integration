"""Switches for the Sobczyk CS5225 integration."""

from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import SobczykConfigEntry
from .entity import CookingEntity, ThermometerEntity

PARALLEL_UPDATES = 0

BLUETOOTH_CONNECTION = SwitchEntityDescription(
    key="bluetooth_connection",
    translation_key="bluetooth_connection",
    entity_category=EntityCategory.CONFIG,
)
COOKING_SESSION = SwitchEntityDescription(
    key="session", translation_key="cooking_session"
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SobczykConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switches."""
    runtime = entry.runtime_data
    async_add_entities(
        [BluetoothConnectionSwitch(runtime.thermometer, BLUETOOTH_CONNECTION)]
    )
    if runtime.cooking is not None:
        async_add_entities([CookingSessionSwitch(runtime.cooking, COOKING_SESSION)])


class BluetoothConnectionSwitch(ThermometerEntity, SwitchEntity):
    """Let Home Assistant hold the connection, or release it for a phone app."""

    @property
    def available(self) -> bool:
        """Return True: the switch belongs to Home Assistant."""
        return True

    @property
    def is_on(self) -> bool:
        """Return whether Home Assistant may connect."""
        return self.coordinator.connection.enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Allow the connection."""
        self.coordinator.set_connection_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Release the connection."""
        self.coordinator.set_connection_enabled(False)


class CookingSessionSwitch(CookingEntity, SwitchEntity):
    """Start and end a cooking session."""

    @property
    def is_on(self) -> bool:
        """Return whether a session is running."""
        return self.coordinator.data.active

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start a session, unless one is running."""
        if not self.is_on:
            self.coordinator.async_apply(
                lambda tracker: tracker.start(dt_util.utcnow())
            )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """End the session."""
        self.coordinator.async_apply(lambda tracker: tracker.stop(dt_util.utcnow()))
