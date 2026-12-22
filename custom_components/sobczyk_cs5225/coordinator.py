"""Coordinators for the Sobczyk CS5225 integration."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
import logging
from typing import Final

from bleak.exc import BleakError
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .bluetooth import ThermometerConnection
from .const import (
    CONF_CONNECTION_TIMEOUT,
    CONF_STALE_AFTER,
    DEFAULT_CONNECTION_TIMEOUT,
    DEFAULT_STALE_AFTER,
    DOMAIN,
)
from .cooking import CookingTracker
from .exceptions import SobczykError
from .models import BaseFrame, Frame, ProbeFrame, ThermometerData
from .protocol import TYPE_PROBE_1, build_alarm_command
from .store import EntryStore

_LOGGER = logging.getLogger(__name__)

STALE_CHECK_INTERVAL: Final = timedelta(seconds=15)
COOKING_UPDATE_INTERVAL: Final = timedelta(seconds=30)
# The thermometer reports the new alarm temperature when it has accepted it.
ALARM_CONFIRM_TIMEOUT: Final = 10

SECTION_CONNECTION: Final = "connection_enabled"
SECTION_COOKING: Final = "cooking"


@dataclass(slots=True)
class SobczykRuntimeData:
    """Objects that live as long as the config entry is loaded."""

    thermometer: ThermometerCoordinator
    cooking: CookingCoordinator | None


type SobczykConfigEntry = ConfigEntry[SobczykRuntimeData]


class ThermometerCoordinator(DataUpdateCoordinator[ThermometerData]):
    """Hold the latest data pushed by the thermometer."""

    config_entry: SobczykConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: SobczykConfigEntry, store: EntryStore
    ) -> None:
        """Initialize the coordinator. It has no polling interval."""
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN)
        self.address: str = entry.data[CONF_ADDRESS]
        self.data = ThermometerData()
        self._store = store
        self._stale_after = timedelta(
            seconds=entry.options.get(CONF_STALE_AFTER, DEFAULT_STALE_AFTER)
        )
        self._freshness = (False, False)
        self._command_lock = asyncio.Lock()
        self.connection = ThermometerConnection(
            hass,
            self.address,
            entry.title,
            connect_timeout=entry.options.get(
                CONF_CONNECTION_TIMEOUT, DEFAULT_CONNECTION_TIMEOUT
            ),
            stale_after=self._stale_after.total_seconds(),
            on_frames=self._handle_frames,
            on_connection_change=self._handle_connection_change,
            enabled=store.get(SECTION_CONNECTION) is not False,
        )

    @callback
    def async_start(self) -> None:
        """Start connecting. Everything stops when the entry is unloaded."""
        self.config_entry.async_on_unload(
            async_track_time_interval(
                self.hass, self._check_freshness, STALE_CHECK_INTERVAL
            )
        )
        self.config_entry.async_create_background_task(
            self.hass, self.connection.run(), f"{DOMAIN} connection"
        )

    @property
    def probe_fresh(self) -> bool:
        """Return whether the probe data is recent."""
        return self._is_fresh(self.data.probe_updated)

    @property
    def base_fresh(self) -> bool:
        """Return whether the base data is recent."""
        return self._is_fresh(self.data.base_updated)

    def _is_fresh(self, updated: datetime | None) -> bool:
        return (
            self.data.connected
            and updated is not None
            and dt_util.utcnow() - updated <= self._stale_after
        )

    @callback
    def set_connection_enabled(self, enabled: bool) -> None:
        """Allow or release the Bluetooth connection."""
        self.connection.set_enabled(enabled)
        self._store.set(SECTION_CONNECTION, enabled)
        self.async_update_listeners()

    async def async_set_alarm_temperature(self, value: int) -> None:
        """Set the alarm on the base, and wait until the base reports it."""
        async with self._command_lock:
            if (probe := self.data.probe) is None or not self.probe_fresh:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="alarm_not_connected"
                )
            if probe.alarm_temperature == value:
                return
            confirmed = asyncio.Event()

            @callback
            def _check() -> None:
                if self.data.probe and self.data.probe.alarm_temperature == value:
                    confirmed.set()

            unsubscribe = self.async_add_listener(_check)
            try:
                await self.connection.async_send_command(
                    build_alarm_command(probe, value)
                )
                async with asyncio.timeout(ALARM_CONFIRM_TIMEOUT):
                    await confirmed.wait()
            except (BleakError, TimeoutError, EOFError, SobczykError) as err:
                _LOGGER.debug("Setting the alarm failed: %r", err)
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="alarm_not_confirmed"
                ) from err
            finally:
                unsubscribe()

    @callback
    def _handle_frames(self, frames: list[Frame]) -> None:
        now = dt_util.utcnow()
        data = replace(self.data, last_communication=now)
        for frame in frames:
            if isinstance(frame, ProbeFrame) and frame.probe == TYPE_PROBE_1:
                data = replace(data, probe=frame, probe_updated=now)
            elif isinstance(frame, BaseFrame):
                data = replace(data, base=frame, base_updated=now)
        self._publish(data)

    @callback
    def _handle_connection_change(self, connected: bool) -> None:
        self._publish(replace(self.data, connected=connected))

    @callback
    def _publish(self, data: ThermometerData) -> None:
        self.data = data
        self._freshness = (self.probe_fresh, self.base_fresh)
        self.async_update_listeners()

    @callback
    def _check_freshness(self, _: datetime) -> None:
        if (self.probe_fresh, self.base_fresh) != self._freshness:
            self._publish(self.data)


class CookingCoordinator(DataUpdateCoordinator[CookingTracker]):
    """Run the cooking helper on top of the thermometer data.

    Everything here is calculated by Home Assistant. The thermometer is not
    aware of it and is never controlled by it.
    """

    config_entry: SobczykConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: SobczykConfigEntry,
        thermometer: ThermometerCoordinator,
        store: EntryStore,
    ) -> None:
        """Initialize the coordinator, restoring an earlier session."""
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} cooking")
        self.data = CookingTracker.from_dict(store.get(SECTION_COOKING))
        self._thermometer = thermometer
        self._store = store
        self._last_sample: datetime | None = None

    @callback
    def async_start(self) -> None:
        """Follow the thermometer until the entry is unloaded."""
        entry = self.config_entry
        entry.async_on_unload(
            self._thermometer.async_add_listener(self._handle_measurement)
        )
        entry.async_on_unload(
            async_track_time_interval(self.hass, self._tick, COOKING_UPDATE_INTERVAL)
        )

    @callback
    def async_apply(self, change: Callable[[CookingTracker], None]) -> None:
        """Apply a change made by the user and publish it."""
        change(self.data)
        self._publish()

    @callback
    def _handle_measurement(self) -> None:
        data = self._thermometer.data
        if (
            not self.data.active
            or not self._thermometer.probe_fresh
            or data.temperature is None
            or data.probe_updated is None
            or data.probe_updated == self._last_sample
        ):
            return
        self._last_sample = data.probe_updated
        self.data.add_sample(data.probe_updated, data.temperature)
        # Reports can arrive every two seconds, mostly with the same value. The
        # interval in async_start keeps the calculated values moving.
        if self.data.as_dict() != self._store.get(SECTION_COOKING):
            self._publish()

    @callback
    def _tick(self, _: datetime) -> None:
        if self.data.active:
            self.async_update_listeners()

    @callback
    def _publish(self) -> None:
        self._store.set(SECTION_COOKING, self.data.as_dict())
        self.async_update_listeners()
