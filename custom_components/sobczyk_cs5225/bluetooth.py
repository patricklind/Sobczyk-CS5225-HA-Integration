"""Bluetooth connection handling for the Sobczyk CS5225.

The thermometer only reports measurements over an active connection, and the
base accepts one connection at a time. Home Assistant picks the adapter or
Bluetooth proxy for every attempt, so failover happens between attempts.

The integration writes to the thermometer in two cases only: the standard
descriptor write that enables notifications, and a command that the user asked for.
"""

import asyncio
from collections import deque
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from datetime import datetime
import logging
from typing import Final

from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .exceptions import FrameError, NoDataError, SobczykError, UnsupportedDeviceError
from .models import BaseFrame, Frame, ProbeFrame, UnknownFrame
from .protocol import (
    COMMAND_CHARACTERISTIC_UUID,
    NOTIFY_CHARACTERISTIC_UUID,
    SERVICE_UUID,
    decode_notification,
)

_LOGGER = logging.getLogger(__name__)

RETRY_DELAY_MIN: Final = 5
RETRY_DELAY_MAX: Final = 300
# After this many failures in a row, only try again at a slow, fixed pace.
MAX_RETRIES: Final = 8
RETRY_COOLDOWN: Final = 900

CONNECT_ATTEMPTS: Final = 2
SUBSCRIBE_TIMEOUT: Final = 10
DISCONNECT_TIMEOUT: Final = 10
WRITE_TIMEOUT: Final = 10
NOTIFICATION_LOG_SIZE: Final = 50


def retry_delay(failures: int) -> int:
    """Return the seconds to wait after a number of failures in a row."""
    if failures >= MAX_RETRIES:
        return RETRY_COOLDOWN
    return min(RETRY_DELAY_MIN * 2 ** max(failures - 1, 0), RETRY_DELAY_MAX)


@dataclass(slots=True)
class ConnectionStatistics:
    """Counters for diagnostics."""

    attempts: int = 0
    sessions: int = 0
    consecutive_failures: int = 0
    valid_notifications: int = 0
    invalid_notifications: int = 0
    unknown_frame_types: set[int] = field(default_factory=set)
    last_connected: datetime | None = None
    last_error: str | None = None
    last_error_time: datetime | None = None
    recent_notifications: deque[tuple[datetime, bytes]] = field(
        default_factory=lambda: deque(maxlen=NOTIFICATION_LOG_SIZE)
    )

    def record_error(self, err: Exception) -> None:
        """Remember why the latest attempt or session ended."""
        self.last_error = type(err).__name__
        self.last_error_time = dt_util.utcnow()


@asynccontextmanager
async def _notification_session(
    hass: HomeAssistant,
    address: str,
    name: str,
    *,
    connect_timeout: float,
    on_notification: Callable[[bytes], None],
    on_disconnect: Callable[[], None],
) -> AsyncGenerator[BleakClientWithServiceCache]:
    """Connect, subscribe, and always disconnect again."""
    device = bluetooth.async_ble_device_from_address(hass, address, connectable=True)
    if device is None:
        raise BleakError("No connectable Bluetooth adapter can reach the thermometer")

    established = False

    def _handle_disconnect(_: BleakClientWithServiceCache) -> None:
        # An attempt that fails before the next one succeeds also ends up here.
        if established:
            on_disconnect()

    async with asyncio.timeout(connect_timeout):
        client = await establish_connection(
            BleakClientWithServiceCache,
            device,
            name,
            disconnected_callback=_handle_disconnect,
            max_attempts=CONNECT_ATTEMPTS,
            ble_device_callback=lambda: (
                bluetooth.async_ble_device_from_address(hass, address, connectable=True)
                or device
            ),
        )

    established = True
    active = True

    def _handle_notification(_: BleakGATTCharacteristic, data: bytearray) -> None:
        if active:
            on_notification(bytes(data))

    try:
        if not client.is_connected:
            raise BleakError("Disconnected while connecting")
        characteristic = client.services.get_characteristic(NOTIFY_CHARACTERISTIC_UUID)
        if characteristic is None or not {
            "notify",
            "indicate",
        } & set(characteristic.properties):
            await client.clear_cache()
            raise UnsupportedDeviceError("Notification characteristic not found")
        async with asyncio.timeout(SUBSCRIBE_TIMEOUT):
            await client.start_notify(characteristic, _handle_notification)
        yield client
    finally:
        active = False
        with suppress(BleakError, TimeoutError, EOFError):
            async with asyncio.timeout(DISCONNECT_TIMEOUT):
                await client.disconnect()


async def async_validate_device(
    hass: HomeAssistant,
    address: str,
    name: str,
    *,
    connect_timeout: float,
    data_timeout: float,
) -> None:
    """Check that the device speaks the expected protocol.

    Raises UnsupportedDeviceError or NoDataError if it does not, and BleakError
    or TimeoutError if the connection fails.
    """
    done = asyncio.Event()
    received = False
    malformed = False

    def _on_notification(data: bytes) -> None:
        nonlocal received, malformed
        try:
            frames = decode_notification(data)
        except FrameError:
            malformed = True
            return
        if any(isinstance(frame, ProbeFrame | BaseFrame) for frame in frames):
            received = True
            done.set()

    async with _notification_session(
        hass,
        address,
        name,
        connect_timeout=connect_timeout,
        on_notification=_on_notification,
        on_disconnect=done.set,
    ):
        try:
            async with asyncio.timeout(data_timeout):
                await done.wait()
        except TimeoutError as err:
            if malformed:
                raise UnsupportedDeviceError("Unknown data format") from err
            raise NoDataError("No data received") from err
        if not received:
            raise BleakError("Disconnected before any data was received")


class ThermometerConnection:
    """Keep one connection to a thermometer and pass on what it reports."""

    def __init__(
        self,
        hass: HomeAssistant,
        address: str,
        name: str,
        *,
        connect_timeout: float,
        stale_after: float,
        on_frames: Callable[[list[Frame]], None],
        on_connection_change: Callable[[bool], None],
        enabled: bool = True,
    ) -> None:
        """Initialize the connection. Nothing happens until run is called."""
        self._hass = hass
        self._address = address
        self._name = name
        self._connect_timeout = connect_timeout
        self._stale_after = stale_after
        self._on_frames = on_frames
        self._on_connection_change = on_connection_change
        self.statistics = ConnectionStatistics()
        self.connected = False
        self._client: BleakClientWithServiceCache | None = None
        # Ends the current attempt or session when the connection is released.
        self._release: asyncio.Timeout | None = None

        self._enabled = asyncio.Event()
        if enabled:
            self._enabled.set()
        # Set when a connectable adapter hears the device.
        self._seen = asyncio.Event()
        # Ends the wait between attempts.
        self._retry_now = asyncio.Event()
        # Ends the current session.
        self._session_over = asyncio.Event()
        # Signals a valid notification to the staleness watchdog.
        self._data_received = asyncio.Event()

    @property
    def enabled(self) -> bool:
        """Return whether the integration may hold a connection."""
        return self._enabled.is_set()

    @callback
    def set_enabled(self, enabled: bool) -> None:
        """Allow a connection, or release it so another app can connect."""
        if enabled:
            self._enabled.set()
            self.retry_now()
        else:
            self._enabled.clear()
            if self._release is not None:
                self._release.reschedule(self._hass.loop.time())
                self._release = None

    @callback
    def retry_now(self) -> None:
        """Forget earlier failures and try again without waiting."""
        self.statistics.consecutive_failures = 0
        self._retry_now.set()

    async def async_send_command(self, command: bytes) -> None:
        """Send one command, without trying again.

        Raises BleakError or TimeoutError if it cannot be sent, and
        UnsupportedDeviceError if the thermometer does not accept commands.
        """
        if (client := self._client) is None:
            raise BleakError("Not connected")
        characteristic = client.services.get_characteristic(COMMAND_CHARACTERISTIC_UUID)
        if (
            characteristic is None
            or characteristic.service_uuid != SERVICE_UUID
            or "write-without-response" not in characteristic.properties
        ):
            raise UnsupportedDeviceError("Command characteristic not found")
        async with asyncio.timeout(WRITE_TIMEOUT):
            await client.write_gatt_char(characteristic, command, response=False)

    async def run(self) -> None:
        """Connect whenever the thermometer is in range, until cancelled."""
        if bluetooth.async_address_present(self._hass, self._address, connectable=True):
            self._seen.set()
        unsubscribe = [
            bluetooth.async_register_advertisement_callback(
                self._hass, self._handle_advertisement, self._address
            ),
            bluetooth.async_track_unavailable(
                self._hass, self._handle_unavailable, self._address, connectable=True
            ),
        ]
        try:
            while True:
                await self._enabled.wait()
                # Never spend a connection attempt on a device nobody hears.
                await self._seen.wait()
                if not self.enabled:
                    continue
                self._seen.clear()
                self._retry_now.clear()
                if await self._run_session():
                    self.statistics.consecutive_failures = 0
                elif self.enabled:
                    self.statistics.consecutive_failures += 1
                await self._wait_before_retry()
        finally:
            for unsub in unsubscribe:
                unsub()

    async def _wait_before_retry(self) -> None:
        delay = retry_delay(self.statistics.consecutive_failures)
        with suppress(TimeoutError):
            async with asyncio.timeout(delay):
                await self._retry_now.wait()

    async def _run_session(self) -> bool:
        """Run one connection and return whether it delivered valid data."""
        statistics = self.statistics
        statistics.attempts += 1
        valid_before = statistics.valid_notifications
        self._session_over.clear()
        self._data_received.clear()
        self._release = release = asyncio.timeout(None)
        try:
            async with (
                release,
                _notification_session(
                    self._hass,
                    self._address,
                    self._name,
                    connect_timeout=self._connect_timeout,
                    on_notification=self._handle_notification,
                    on_disconnect=self._session_over.set,
                ) as client,
            ):
                self._client = client
                statistics.sessions += 1
                statistics.last_connected = dt_util.utcnow()
                self._set_connected(True)
                try:
                    await self._wait_until_over()
                finally:
                    # From here on, only the disconnection is left to do.
                    self._release = None
        except (BleakError, TimeoutError, EOFError, SobczykError) as err:
            if release.expired():
                _LOGGER.debug("%s: connection released", self._name)
            else:
                statistics.record_error(err)
                _LOGGER.debug("%s: connection ended: %r", self._name, err)
        except Exception as err:
            # An unforeseen error must not end reconnection for good.
            statistics.record_error(err)
            _LOGGER.exception("%s: unexpected connection error", self._name)
        finally:
            self._release = None
            self._client = None
            self._set_connected(False)
        return statistics.valid_notifications > valid_before

    async def _wait_until_over(self) -> None:
        """Return when the session ends; raise if the device goes silent."""
        over = asyncio.create_task(self._session_over.wait())
        try:
            while not over.done():
                self._data_received.clear()
                data = asyncio.create_task(self._data_received.wait())
                try:
                    done, _ = await asyncio.wait(
                        (over, data),
                        timeout=self._stale_after,
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                finally:
                    data.cancel()
                if not done:
                    raise NoDataError("No valid data received in time")
        finally:
            over.cancel()

    @callback
    def _set_connected(self, connected: bool) -> None:
        if connected != self.connected:
            self.connected = connected
            self._on_connection_change(connected)

    @callback
    def _handle_notification(self, data: bytes) -> None:
        statistics = self.statistics
        statistics.recent_notifications.append((dt_util.utcnow(), data))
        try:
            frames = decode_notification(data)
        except FrameError as err:
            statistics.invalid_notifications += 1
            _LOGGER.debug("%s: ignored malformed data: %s", self._name, err)
            return
        statistics.valid_notifications += 1
        statistics.unknown_frame_types.update(
            frame.frame_type for frame in frames if isinstance(frame, UnknownFrame)
        )
        self._data_received.set()
        self._on_frames(frames)

    @callback
    def _handle_advertisement(
        self, service_info: bluetooth.BluetoothServiceInfoBleak
    ) -> None:
        if service_info.connectable:
            self._seen.set()

    @callback
    def _handle_unavailable(self, _: bluetooth.BluetoothServiceInfoBleak) -> None:
        """Start afresh once a device that disappeared comes back."""
        if not self.connected:
            self._seen.clear()
            self.retry_now()
