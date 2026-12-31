"""Helpers shared by the tests."""

import asyncio
from collections.abc import Callable
import json
from pathlib import Path
import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock

from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData
from home_assistant_bluetooth import BluetoothServiceInfoBleak
from homeassistant.components.bluetooth import async_get_advertisement_callback
from homeassistant.core import HomeAssistant

from custom_components.sobczyk_cs5225.protocol import (
    COMMAND_CHARACTERISTIC_UUID,
    NOTIFY_CHARACTERISTIC_UUID,
    SERVICE_UUID,
    checksum,
)

# Addresses from the range reserved for documentation.
ADDRESS = "00:00:5E:00:53:01"
OTHER_ADDRESS = "00:00:5E:00:53:02"

FRAMES: dict[str, Any] = json.loads(
    (Path(__file__).parent / "fixtures" / "joybibiq_frames.json").read_text()
)
PROBE_FRAME = bytes.fromhex(FRAMES["probe_frames"][0]["data"])
BASE_FRAME = bytes.fromhex(FRAMES["base_frames"][0]["data"])


def synthetic_frame(frame_type: int, payload: bytes) -> bytes:
    """Build a frame for infrastructure tests. This is not hardware evidence."""
    body = bytes((0xCC, 0xDD, 0x0A, frame_type)) + payload
    return body + bytes((checksum(body),))


def synthetic_probe(
    temperature: int, *, alarm: int = 60, status: int = 0x04, probe: int = 1
) -> bytes:
    """Build a probe frame with a chosen temperature."""
    return synthetic_frame(probe, bytes((temperature + 50, 144, 0, alarm + 50, status)))


def service_info(
    address: str = ADDRESS, name: str = "JOYBIBIQ", *, connectable: bool = True
) -> BluetoothServiceInfoBleak:
    """Return an advertisement like that of a CS5225: a name and nothing else."""
    return BluetoothServiceInfoBleak(
        name=name,
        address=address,
        rssi=-65,
        manufacturer_data={},
        service_data={},
        service_uuids=[],
        source="local",
        device=BLEDevice(address, name, {}),
        advertisement=AdvertisementData(
            local_name=name,
            manufacturer_data={},
            service_data={},
            service_uuids=[],
            tx_power=None,
            rssi=-65,
            platform_data=(),
        ),
        connectable=connectable,
        time=time.monotonic(),
        tx_power=None,
    )


def advertise(
    hass: HomeAssistant, info: BluetoothServiceInfoBleak | None = None
) -> None:
    """Let Home Assistant hear an advertisement."""
    async_get_advertisement_callback(hass)(info or service_info())


async def wait_for(condition: Callable[[], bool]) -> None:
    """Wait for something that happens in a background task."""
    async with asyncio.timeout(5):
        while not condition():  # noqa: ASYNC110
            await asyncio.sleep(0.001)


class FakeThermometer:
    """Stand in for the Bluetooth stack and the thermometer behind it."""

    def __init__(self) -> None:
        """Initialize a thermometer that connects and sends one report."""
        self.error: Exception | None = None
        self.has_characteristic = True
        self.is_connected = True
        self.on_subscribe: list[bytes] = [BASE_FRAME, PROBE_FRAME]
        self.attempts: list[str] = []
        self.clients: list[MagicMock] = []
        self._notify: dict[str, Callable[[Any, bytearray], None]] = {}
        self._disconnected: dict[str, Callable[[Any], None]] = {}

    @property
    def client(self) -> MagicMock:
        """Return the latest client."""
        return self.clients[-1]

    async def establish_connection(
        self,
        client_class: type,
        device: BLEDevice,
        name: str,
        disconnected_callback: Callable[[Any], None],
        **kwargs: Any,
    ) -> MagicMock:
        """Replace bleak_retry_connector.establish_connection."""
        address = device.address
        self.attempts.append(address)
        if self.error is not None:
            raise self.error
        client = MagicMock(is_connected=self.is_connected)
        characteristics = {
            NOTIFY_CHARACTERISTIC_UUID: MagicMock(properties=["notify"]),
            COMMAND_CHARACTERISTIC_UUID: MagicMock(
                properties=["write-without-response"], service_uuid=SERVICE_UUID
            ),
        }
        client.services.get_characteristic.side_effect = lambda uuid: (
            characteristics.get(uuid) if self.has_characteristic else None
        )

        async def _start_notify(_: Any, callback: Callable[..., None]) -> None:
            self._notify[address] = callback
            for data in self.on_subscribe:
                callback(None, bytearray(data))

        client.start_notify = AsyncMock(side_effect=_start_notify)
        client.disconnect = AsyncMock()
        client.clear_cache = AsyncMock()
        client.write_gatt_char = AsyncMock()
        self._disconnected[address] = disconnected_callback
        self.clients.append(client)
        return client

    def accept_alarms(self, temperature: int = 24) -> None:
        """Report every alarm temperature that is sent, as the thermometer does."""

        def _accept(_: Any, command: bytes, **kwargs: Any) -> None:
            self.send(synthetic_probe(temperature, alarm=command[7] - 50))

        self.client.write_gatt_char.side_effect = _accept

    def send(self, data: bytes, address: str = ADDRESS) -> None:
        """Send a notification."""
        self._notify[address](None, bytearray(data))

    def drop(self, address: str = ADDRESS) -> None:
        """Lose the connection."""
        self._disconnected[address](None)
