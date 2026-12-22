"""Tests for the Bluetooth connection."""

import asyncio
from unittest.mock import patch

from bleak.exc import BleakError
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sobczyk_cs5225.bluetooth import (
    MAX_RETRIES,
    RETRY_COOLDOWN,
    RETRY_DELAY_MAX,
    RETRY_DELAY_MIN,
    async_validate_device,
    retry_delay,
)
from custom_components.sobczyk_cs5225.exceptions import (
    NoDataError,
    UnsupportedDeviceError,
)

from .common import ADDRESS, PROBE_FRAME, FakeThermometer, advertise, wait_for


async def _validate(hass: HomeAssistant, data_timeout: float = 0.01) -> None:
    await async_validate_device(
        hass, ADDRESS, "test", connect_timeout=5, data_timeout=data_timeout
    )


def test_retry_delay_grows_and_then_slows_down() -> None:
    delays = [retry_delay(failures) for failures in range(MAX_RETRIES + 5)]
    assert delays[:4] == [RETRY_DELAY_MIN, RETRY_DELAY_MIN, 10, 20]
    assert max(delays[:MAX_RETRIES]) == RETRY_DELAY_MAX
    assert set(delays[MAX_RETRIES:]) == {RETRY_COOLDOWN}


async def test_validation_accepts_known_frames(
    hass: HomeAssistant, thermometer: FakeThermometer
) -> None:
    advertise(hass)
    await _validate(hass)
    thermometer.client.disconnect.assert_awaited_once()
    thermometer.client.write_gatt_char.assert_not_called()


async def test_validation_requires_the_characteristic(
    hass: HomeAssistant, thermometer: FakeThermometer
) -> None:
    thermometer.has_characteristic = False
    advertise(hass)
    with pytest.raises(UnsupportedDeviceError):
        await _validate(hass)
    thermometer.client.disconnect.assert_awaited_once()


@pytest.mark.parametrize(
    ("data", "error"),
    [([], NoDataError), ([b"\xcc\xdd\x10" + bytes(13)], UnsupportedDeviceError)],
)
async def test_validation_without_valid_data(
    hass: HomeAssistant,
    thermometer: FakeThermometer,
    data: list[bytes],
    error: type[Exception],
) -> None:
    thermometer.on_subscribe = data
    advertise(hass)
    with pytest.raises(error):
        await _validate(hass)
    thermometer.client.disconnect.assert_awaited_once()


async def test_validation_needs_a_connectable_path(
    hass: HomeAssistant, thermometer: FakeThermometer
) -> None:
    with pytest.raises(BleakError):
        await _validate(hass)
    assert not thermometer.attempts


async def test_connection_never_writes(
    loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    assert not thermometer.client.write_gatt_char.called
    assert not thermometer.client.write_gatt_descriptor.called


async def test_malformed_data_is_counted_and_ignored(
    loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    coordinator = loaded.runtime_data.thermometer
    before = coordinator.data
    for data in (b"", b"\x00", PROBE_FRAME[:-1], b"\xff" * 200):
        thermometer.send(data)
    assert coordinator.data == before
    assert coordinator.connection.statistics.invalid_notifications == 4
    assert coordinator.connection.connected


async def test_notification_log_is_bounded(
    loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    for _ in range(500):
        thermometer.send(PROBE_FRAME)
    log = loaded.runtime_data.thermometer.connection.statistics.recent_notifications
    assert len(log) == 50


async def test_connection_timeout(
    hass: HomeAssistant, thermometer: FakeThermometer
) -> None:
    async def _hang(*args: object, **kwargs: object) -> None:
        await asyncio.sleep(60)

    advertise(hass)
    with (
        patch("custom_components.sobczyk_cs5225.bluetooth.establish_connection", _hang),
        pytest.raises(TimeoutError),
    ):
        await async_validate_device(
            hass, ADDRESS, "test", connect_timeout=0.01, data_timeout=1
        )


async def test_data_after_the_session_is_ignored(
    loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    connection = loaded.runtime_data.thermometer.connection
    valid = connection.statistics.valid_notifications
    thermometer.drop()
    await wait_for(lambda: not connection.connected)
    thermometer.send(PROBE_FRAME)
    assert connection.statistics.valid_notifications == valid
