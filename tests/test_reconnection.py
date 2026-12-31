"""Tests for recovery after lost connections."""

import asyncio
from typing import Any
from unittest.mock import MagicMock, patch

from bleak.exc import BleakError
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sobczyk_cs5225 import bluetooth
from custom_components.sobczyk_cs5225.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .common import ADDRESS, FakeThermometer, advertise, service_info, wait_for


async def test_reconnects_when_heard_again(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    connection = loaded.runtime_data.thermometer.connection
    thermometer.drop()
    await wait_for(lambda: not connection.connected)
    thermometer.client.disconnect.assert_awaited_once()

    # Silence means switched off or out of range: do not waste attempts.
    await asyncio.sleep(0.05)
    assert len(thermometer.attempts) == 1

    advertise(hass)
    await wait_for(lambda: connection.connected)
    assert len(thermometer.attempts) == 2
    assert connection.statistics.consecutive_failures == 0


async def test_a_listen_only_proxy_does_not_trigger_attempts(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    connection = loaded.runtime_data.thermometer.connection
    thermometer.drop()
    await wait_for(lambda: not connection.connected)
    advertise(hass, service_info(connectable=False))
    await asyncio.sleep(0.05)
    assert len(thermometer.attempts) == 1


@pytest.mark.parametrize(
    "error", [BleakError("failed"), TimeoutError(), EOFError(), ValueError("surprise")]
)
async def test_recovers_from_errors(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    thermometer: FakeThermometer,
    error: Exception,
) -> None:
    thermometer.error = error
    advertise(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    connection = entry.runtime_data.thermometer.connection
    await wait_for(lambda: connection.statistics.consecutive_failures == 1)
    statistics = connection.statistics
    assert statistics.last_error == type(error).__name__
    assert statistics.last_error_time is not None
    assert statistics.last_connected is None

    thermometer.error = None
    advertise(hass)
    await wait_for(lambda: connection.connected)
    # The diagnostics show that the error is older than the connection.
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    details = diagnostics["connection"]
    assert details["last_error"] == type(error).__name__
    assert details["last_error_time"] < details["last_connected"]


async def test_waits_between_failures(
    hass: HomeAssistant, entry: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    thermometer.error = BleakError("failed")
    advertise(hass)
    with patch(
        "custom_components.sobczyk_cs5225.bluetooth.retry_delay", return_value=60
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        connection = entry.runtime_data.thermometer.connection
        await wait_for(lambda: connection.statistics.consecutive_failures == 1)
        for _ in range(100):
            advertise(hass)
        await asyncio.sleep(0.05)
        assert len(thermometer.attempts) == 1

        # The user can skip the wait.
        thermometer.error = None
        connection.retry_now()
        await wait_for(lambda: connection.connected)


async def test_silent_connection_is_renewed(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    connection = loaded.runtime_data.thermometer.connection
    connection._stale_after = 0.01
    thermometer.drop()
    await wait_for(lambda: not connection.connected)
    advertise(hass)
    await wait_for(lambda: connection.statistics.last_error == "NoDataError")
    assert not connection.connected


async def test_duplicate_advertisements_make_one_connection(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    for _ in range(20):
        advertise(hass)
    await asyncio.sleep(0.05)
    assert thermometer.attempts == [ADDRESS]


async def test_connection_can_be_released(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    coordinator = loaded.runtime_data.thermometer
    coordinator.set_connection_enabled(False)
    await wait_for(lambda: not coordinator.connection.connected)
    thermometer.client.disconnect.assert_awaited_once()
    advertise(hass)
    await asyncio.sleep(0.05)
    assert len(thermometer.attempts) == 1

    coordinator.set_connection_enabled(True)
    await wait_for(lambda: coordinator.connection.connected)


async def test_release_survives_a_reload(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    loaded.runtime_data.thermometer.set_connection_enabled(False)
    assert await hass.config_entries.async_reload(loaded.entry_id)
    assert not loaded.runtime_data.thermometer.connection.enabled


async def test_reload_disconnects_and_connects_again(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    first = thermometer.client
    assert await hass.config_entries.async_reload(loaded.entry_id)
    first.disconnect.assert_awaited_once()
    await wait_for(lambda: loaded.runtime_data.thermometer.connection.connected)
    assert len(thermometer.attempts) == 2


async def test_unload_releases_everything(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    assert await hass.config_entries.async_unload(loaded.entry_id)
    assert loaded.state is ConfigEntryState.NOT_LOADED
    thermometer.client.disconnect.assert_awaited_once()
    advertise(hass)
    await asyncio.sleep(0.05)
    assert len(thermometer.attempts) == 1


async def test_disconnects_when_home_assistant_stops(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    await hass.async_stop(force=True)
    await wait_for(lambda: thermometer.client.disconnect.await_count == 1)


async def test_disconnection_during_an_earlier_attempt_is_ignored(
    hass: HomeAssistant, entry: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    """One call can try twice, and reports the disconnection of the first attempt."""
    establish = thermometer.establish_connection

    async def _second_attempt(*args: Any, **kwargs: Any) -> MagicMock:
        kwargs["disconnected_callback"](None)
        return await establish(*args, **kwargs)

    advertise(hass)
    with patch.object(bluetooth, "establish_connection", _second_attempt):
        assert await hass.config_entries.async_setup(entry.entry_id)
        connection = entry.runtime_data.thermometer.connection
        await wait_for(lambda: connection.statistics.sessions == 1)
        await asyncio.sleep(0.05)
    assert connection.connected
    thermometer.drop()
    await wait_for(lambda: not connection.connected)


async def test_disconnected_before_subscribing(
    hass: HomeAssistant, entry: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    thermometer.is_connected = False
    advertise(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    connection = entry.runtime_data.thermometer.connection
    await wait_for(lambda: connection.statistics.consecutive_failures == 1)
    assert connection.statistics.last_error == "BleakError"
    assert connection.statistics.sessions == 0


@pytest.mark.parametrize("turn_on_again", [False, True])
async def test_release_during_an_attempt(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    thermometer: FakeThermometer,
    turn_on_again: bool,
) -> None:
    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def _slow(*args: Any, **kwargs: Any) -> None:
        started.set()
        try:
            await asyncio.sleep(60)
        finally:
            cancelled.set()

    advertise(hass)
    with patch.object(bluetooth, "establish_connection", _slow):
        assert await hass.config_entries.async_setup(entry.entry_id)
        coordinator = entry.runtime_data.thermometer
        await started.wait()
        coordinator.set_connection_enabled(False)
        if turn_on_again:
            coordinator.set_connection_enabled(True)
        await wait_for(cancelled.is_set)
    assert not coordinator.connection.connected
    assert coordinator.connection.statistics.last_error is None

    advertise(hass)
    if turn_on_again:
        await wait_for(lambda: coordinator.connection.connected)
        await asyncio.sleep(0.05)
        assert coordinator.connection.connected
    else:
        await asyncio.sleep(0.05)
        assert not thermometer.attempts


async def test_returning_device_is_tried_without_waiting(
    hass: HomeAssistant, entry: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    thermometer.error = BleakError("failed")
    advertise(hass)
    with patch(
        "custom_components.sobczyk_cs5225.bluetooth.retry_delay", return_value=60
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        connection = entry.runtime_data.thermometer.connection
        await wait_for(lambda: connection.statistics.consecutive_failures == 1)
        thermometer.error = None
        connection._handle_unavailable(service_info())
        await asyncio.sleep(0.05)
        assert not connection.connected
        advertise(hass)
        await wait_for(lambda: connection.connected)
