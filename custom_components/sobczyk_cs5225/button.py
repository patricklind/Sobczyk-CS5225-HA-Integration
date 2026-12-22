"""Buttons for the Sobczyk CS5225 integration."""

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .cooking import CookingTracker
from .coordinator import SobczykConfigEntry
from .entity import CookingEntity, ThermometerEntity

PARALLEL_UPDATES = 0

RETRY_CONNECTION = ButtonEntityDescription(
    key="retry_connection",
    translation_key="retry_connection",
    entity_category=EntityCategory.DIAGNOSTIC,
)
RESET_SESSION = ButtonEntityDescription(
    key="reset_session", translation_key="reset_session"
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SobczykConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the buttons."""
    runtime = entry.runtime_data
    async_add_entities([RetryConnectionButton(runtime.thermometer, RETRY_CONNECTION)])
    if runtime.cooking is not None:
        async_add_entities([ResetSessionButton(runtime.cooking, RESET_SESSION)])


class RetryConnectionButton(ThermometerEntity, ButtonEntity):
    """Skip the wait before the next connection attempt."""

    @property
    def available(self) -> bool:
        """Return whether a retry can do anything."""
        connection = self.coordinator.connection
        return connection.enabled and not connection.connected

    async def async_press(self) -> None:
        """Retry now."""
        self.coordinator.connection.retry_now()


class ResetSessionButton(CookingEntity, ButtonEntity):
    """Clear the cooking session."""

    async def async_press(self) -> None:
        """Reset the session."""
        self.coordinator.async_apply(CookingTracker.reset)
