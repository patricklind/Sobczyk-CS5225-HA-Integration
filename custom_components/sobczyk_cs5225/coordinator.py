"""Coordinators for the Sobczyk CS5225 integration."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
import logging
import math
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
from .protocol import (
    ALARM_MAX,
    ALARM_MIN,
    TYPE_PROBE_1,
    build_alarm_command,
    build_base_command,
)
from .store import EntryStore

_LOGGER = logging.getLogger(__name__)

STALE_CHECK_INTERVAL: Final = timedelta(seconds=15)
COOKING_UPDATE_INTERVAL: Final = timedelta(seconds=30)
# The thermometer reports a new setting when it has accepted it.
COMMAND_CONFIRM_TIMEOUT: Final = 10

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
        self._first_report = True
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

    async def _async_update_data(self) -> ThermometerData:
        """Return the latest data: the thermometer cannot be asked for more."""
        return self.data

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
        """Set the alarm on the base."""
        async with self._command_lock:
            if (probe := self.data.probe) is None or not self.probe_fresh:
                raise self._not_connected()
            await self._async_command(
                build_alarm_command(probe, value),
                lambda data: (
                    data.probe is not None and data.probe.alarm_temperature == value
                ),
            )

    async def async_set_sound(self, sound_on: bool) -> None:
        """Turn the sound of the base on or off."""
        await self._async_base_command(
            lambda base: build_base_command(base, sound_on=sound_on),
            lambda base: base.sound_on is sound_on,
        )

    async def async_set_fahrenheit(self, fahrenheit: bool) -> None:
        """Choose the unit on the display of the base."""
        await self._async_base_command(
            lambda base: build_base_command(base, fahrenheit=fahrenheit),
            lambda base: base.fahrenheit is fahrenheit,
        )

    async def async_stop_alarm(self) -> None:
        """Stop the alarm that is sounding."""
        await self._async_base_command(
            lambda base: build_base_command(base, stop_alarm=True),
            lambda base: not base.alarm_sounding,
        )

    async def _async_base_command(
        self, build: Callable[[BaseFrame], bytes], is_done: Callable[[BaseFrame], bool]
    ) -> None:
        async with self._command_lock:
            if (base := self.data.base) is None or not self.base_fresh:
                raise self._not_connected()
            await self._async_command(
                build(base),
                lambda data: data.base is not None and is_done(data.base),
            )

    @staticmethod
    def _not_connected() -> HomeAssistantError:
        return HomeAssistantError(
            translation_domain=DOMAIN, translation_key="command_not_connected"
        )

    async def _async_command(
        self, command: bytes, is_done: Callable[[ThermometerData], bool]
    ) -> None:
        """Send a command once, and wait until the thermometer reports the change."""
        if is_done(self.data):
            return
        confirmed = asyncio.Event()

        @callback
        def _check() -> None:
            if is_done(self.data):
                confirmed.set()

        unsubscribe = self.async_add_listener(_check)
        try:
            await self.connection.async_send_command(command)
            async with asyncio.timeout(COMMAND_CONFIRM_TIMEOUT):
                await confirmed.wait()
        except (BleakError, TimeoutError, EOFError, SobczykError) as err:
            _LOGGER.debug("The command failed: %r", err)
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="command_not_confirmed"
            ) from err
        finally:
            unsubscribe()

    @callback
    def _handle_frames(self, frames: list[Frame]) -> None:
        now = dt_util.utcnow()
        data = replace(self.data, last_communication=now)
        for frame in frames:
            if isinstance(frame, ProbeFrame) and frame.probe == TYPE_PROBE_1:
                first, self._first_report = self._first_report, False
                if first and frame.temperature == 0:
                    # The base can send 0 °C before it has a reading from the probe.
                    # If it really is 0 °C, the next report says so again.
                    continue
                data = replace(data, probe=frame, probe_updated=now)
            elif isinstance(frame, BaseFrame):
                data = replace(data, base=frame, base_updated=now)
        self._publish(data)

    @callback
    def _handle_connection_change(self, connected: bool) -> None:
        data = replace(self.data, connected=connected)
        if not connected:
            # The base may have been restarted with other settings, so wait for its
            # next reports instead of showing the old ones after a reconnection.
            self._first_report = True
            data = replace(data, probe_updated=None, base_updated=None)
        self._publish(data)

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

    Everything here is calculated by Home Assistant. Only a target that the user
    sets is passed on, as the alarm temperature of the base.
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

    async def _async_update_data(self) -> CookingTracker:
        """Return the current state, which follows the thermometer."""
        return self.data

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

    async def async_set_target(self, change: Callable[[CookingTracker], None]) -> None:
        """Apply a new target, and set the alarm on the base to match.

        Without a connection only the target changes. It is not sent later, because
        nothing is written to the thermometer unless the user asks for it then.
        """
        self.async_apply(change)
        if (alarm := self.alarm_for_target) is not None:
            await self._thermometer.async_set_alarm_temperature(alarm)

    @property
    def alarm_for_target(self) -> int | None:
        """Return the target as an alarm temperature, if the base can be told now."""
        target = self.data.target
        if target is None or not self._thermometer.probe_fresh:
            return None
        # The thermometer reports whole degrees, so rounding up makes the base and the
        # target agree on when it is done. A target set in °F has decimals in °C.
        alarm = math.ceil(round(target, 2))
        return alarm if ALARM_MIN <= alarm <= ALARM_MAX else None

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
