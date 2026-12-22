"""Selects for the Sobczyk CS5225 integration."""

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .cooking import CookingPreset
from .coordinator import SobczykConfigEntry
from .entity import CookingEntity, ThermometerEntity

PARALLEL_UPDATES = 0

CELSIUS = "celsius"
FAHRENHEIT = "fahrenheit"

DISPLAY_UNIT = SelectEntityDescription(
    key="display_unit",
    translation_key="display_unit",
    entity_category=EntityCategory.CONFIG,
    options=[CELSIUS, FAHRENHEIT],
)
COOKING_PRESET = SelectEntityDescription(
    key="preset", translation_key="cooking_preset", options=list(CookingPreset)
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SobczykConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the selects."""
    runtime = entry.runtime_data
    async_add_entities([DisplayUnitSelect(runtime.thermometer, DISPLAY_UNIT)])
    if runtime.cooking is not None:
        async_add_entities([CookingPresetSelect(runtime.cooking, COOKING_PRESET)])


class DisplayUnitSelect(ThermometerEntity, SelectEntity):
    """The unit on the display of the base. Changing it sends a command."""

    @property
    def available(self) -> bool:
        """Return whether the base can be told."""
        return self.coordinator.base_fresh

    @property
    def current_option(self) -> str | None:
        """Return the unit that the base reports."""
        if (base := self.coordinator.data.base) is None:
            return None
        return FAHRENHEIT if base.fahrenheit else CELSIUS

    async def async_select_option(self, option: str) -> None:
        """Change the unit."""
        await self.coordinator.async_set_fahrenheit(option == FAHRENHEIT)


class CookingPresetSelect(CookingEntity, SelectEntity):
    """A preset that sets the target, and with it the alarm on the base."""

    @property
    def current_option(self) -> str:
        """Return the selected preset."""
        return self.coordinator.data.preset

    async def async_select_option(self, option: str) -> None:
        """Select a preset."""
        preset = CookingPreset(option)
        if preset is CookingPreset.CUSTOM:
            # Keeps the target, so there is nothing to tell the base.
            self.coordinator.async_apply(lambda tracker: tracker.set_preset(preset))
        else:
            await self.coordinator.async_set_target(
                lambda tracker: tracker.set_preset(preset)
            )
