"""Persistent state that must survive a Home Assistant restart."""

from typing import Any, Final

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store

from .const import DOMAIN

STORAGE_VERSION: Final = 1
SAVE_DELAY: Final = 5


class EntryStore:
    """Named sections of state for one config entry."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Initialize the store."""
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}"
        )
        self._data: dict[str, Any] = {}

    async def async_load(self) -> None:
        """Load the stored state."""
        self._data = await self._store.async_load() or {}

    @callback
    def get(self, section: str) -> Any:
        """Return a section, or None if it was never saved."""
        return self._data.get(section)

    @callback
    def set(self, section: str, value: Any) -> None:
        """Replace a section and save soon."""
        self._data[section] = value
        self._store.async_delay_save(lambda: self._data, SAVE_DELAY)

    async def async_save(self) -> None:
        """Save now."""
        await self._store.async_save(self._data)

    async def async_remove(self) -> None:
        """Delete the stored state."""
        await self._store.async_remove()
