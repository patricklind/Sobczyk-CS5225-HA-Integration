"""Buttons for the Sobczyk CS5225 integration."""

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .cooking import CookingTracker
from .coordinator import CookingCoordinator, SobczykConfigEntry, ThermometerCoordinator
from .entity import CookingEntity, ThermometerEntity, cooking_unique_id
from .protocol import ALARM_MAX, ALARM_MIN

PARALLEL_UPDATES = 0

RETRY_CONNECTION = ButtonEntityDescription(
    key="retry_connection",
    translation_key="retry_connection",
    entity_category=EntityCategory.DIAGNOSTIC,
)
STOP_ALARM = ButtonEntityDescription(key="stop_alarm", translation_key="stop_alarm")
USE_TARGET = ButtonEntityDescription(
    key="use_target_as_alarm", translation_key="use_target_as_alarm"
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
    async_add_entities(
        [
            RetryConnectionButton(runtime.thermometer, RETRY_CONNECTION),
            StopAlarmButton(runtime.thermometer, STOP_ALARM),
        ]
    )
    if runtime.cooking is not None:
        async_add_entities(
            [
                ResetSessionButton(runtime.cooking, RESET_SESSION),
                UseTargetButton(runtime.thermometer, runtime.cooking),
            ]
        )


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


class StopAlarmButton(ThermometerEntity, ButtonEntity):
    """Stop the alarm that is sounding on the base."""

    @property
    def available(self) -> bool:
        """Return whether there is an alarm to stop."""
        base = self.coordinator.data.base
        return self.coordinator.base_fresh and base is not None and base.alarm_sounding

    async def async_press(self) -> None:
        """Stop the alarm."""
        await self.coordinator.async_stop_alarm()


class UseTargetButton(ThermometerEntity, ButtonEntity):
    """Set the alarm on the base to the target of the cooking helper."""

    def __init__(
        self, coordinator: ThermometerCoordinator, cooking: CookingCoordinator
    ) -> None:
        """Initialize the button. It follows the connection to the thermometer."""
        super().__init__(coordinator, USE_TARGET)
        self._cooking = cooking
        self._attr_unique_id = cooking_unique_id(
            coordinator.config_entry, USE_TARGET.key
        )

    async def async_added_to_hass(self) -> None:
        """Follow the target too."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self._cooking.async_add_listener(self._handle_coordinator_update)
        )

    @property
    def available(self) -> bool:
        """Return whether there is a target that the base accepts."""
        target = self._cooking.data.target
        return (
            self.coordinator.probe_fresh
            and target is not None
            and ALARM_MIN <= round(target) <= ALARM_MAX
        )

    async def async_press(self) -> None:
        """Send the target to the base."""
        if (target := self._cooking.data.target) is not None:
            await self.coordinator.async_set_alarm_temperature(round(target))


class ResetSessionButton(CookingEntity, ButtonEntity):
    """Clear the cooking session."""

    async def async_press(self) -> None:
        """Reset the session."""
        self.coordinator.async_apply(CookingTracker.reset)
