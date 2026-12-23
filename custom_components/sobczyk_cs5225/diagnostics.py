"""Diagnostics for the Sobczyk CS5225 integration."""

from dataclasses import asdict
from datetime import datetime
from typing import Any

from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant

from .coordinator import SobczykConfigEntry

REDACTED = "**REDACTED**"


def _redact_address(data: bytes, address: str) -> str:
    """Return the data as hex, without the device address in either byte order."""
    text = data.hex()
    if len(needle := address.replace(":", "").replace("-", "").lower()) == 12:
        for value in (needle, bytes.fromhex(needle)[::-1].hex()):
            text = text.replace(value, REDACTED)
    return text


def _isoformat(time: datetime | None) -> str | None:
    return time.isoformat() if time else None


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SobczykConfigEntry
) -> dict[str, Any]:
    """Return diagnostics without the address or the name given to the device."""
    runtime = entry.runtime_data
    thermometer = runtime.thermometer
    connection = thermometer.connection
    statistics = connection.statistics
    address = entry.data[CONF_ADDRESS]
    return {
        "options": dict(entry.options),
        "connection": {
            "enabled": connection.enabled,
            "connected": connection.connected,
            "attempts": statistics.attempts,
            "sessions": statistics.sessions,
            "consecutive_failures": statistics.consecutive_failures,
            "valid_notifications": statistics.valid_notifications,
            "invalid_notifications": statistics.invalid_notifications,
            "unknown_frame_types": sorted(statistics.unknown_frame_types),
            # An error from before the latest connection has been recovered from.
            "last_connected": _isoformat(statistics.last_connected),
            "last_error": statistics.last_error,
            "last_error_time": _isoformat(statistics.last_error_time),
        },
        "data": asdict(thermometer.data),
        "recent_notifications": [
            {"time": time.isoformat(), "data": _redact_address(data, address)}
            for time, data in statistics.recent_notifications
        ],
        "cooking": runtime.cooking.data.as_dict() if runtime.cooking else None,
    }
