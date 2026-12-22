"""Selects for the Sobczyk CS5225 integration."""

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .cooking import CookingPreset
from .coordinator import SobczykConfigEntry
from .entity import CookingEntity

PARALLEL_UPDATES = 0

COOKING_PRESET = SelectEntityDescription(
    key="preset", translation_key="cooking_preset", options=list(CookingPreset)
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SobczykConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the cooking preset."""
    if (cooking := entry.runtime_data.cooking) is not None:
        async_add_entities([CookingPresetSelect(cooking, COOKING_PRESET)])


class CookingPresetSelect(CookingEntity, SelectEntity):
    """A preset that sets the target of the cooking helper."""

    @property
    def current_option(self) -> str:
        """Return the selected preset."""
        return self.coordinator.data.preset

    async def async_select_option(self, option: str) -> None:
        """Select a preset."""
        preset = CookingPreset(option)
        self.coordinator.async_apply(lambda tracker: tracker.set_preset(preset))
