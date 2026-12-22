"""Tests for setting the alarm on the base. The thermometer is simulated."""

from unittest.mock import patch

from bleak.exc import BleakError
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sobczyk_cs5225.models import ProbeFrame
from custom_components.sobczyk_cs5225.protocol import (
    COMMAND_CHARACTERISTIC_UUID,
    build_alarm_command,
    decode_frame,
)

from .common import FakeThermometer, synthetic_probe, wait_for

ALARM = "number.sobczyk_cs5225_5301_set_alarm_temperature_on_base"


async def _set(hass: HomeAssistant, value: int) -> None:
    await hass.services.async_call(
        "number", "set_value", {"entity_id": ALARM, "value": value}, blocking=True
    )


def test_command_matches_the_published_example() -> None:
    """The example is in docs/PROTOCOL.md of Coffee0297/open-meat-probe."""
    probe = ProbeFrame(
        probe=1,
        temperature=39,
        alarm_temperature=75,
        battery_raw=0x8B,
        food_type=0,
        status=0x04,
    )
    assert build_alarm_command(probe, 60) == bytes.fromhex("CCAA0A015905006E005F")


def test_command_repeats_the_rest_of_the_report() -> None:
    """Uses a report from a CS5225, which has a food type."""
    probe = decode_frame(bytes.fromhex("CCDD0A014E9E077F04B6"))
    assert isinstance(probe, ProbeFrame)
    command = build_alarm_command(probe, 70)
    assert command[3:9] == bytes((1, 0x4E, (0x9E + 122) & 0xFF, 7, 120, 0))


@pytest.mark.parametrize("value", [0, 101])
def test_command_has_limits(value: int) -> None:
    probe = decode_frame(synthetic_probe(20))
    assert isinstance(probe, ProbeFrame)
    with pytest.raises(ValueError, match="out of range"):
        build_alarm_command(probe, value)


async def test_set_alarm(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    write = thermometer.client.write_gatt_char
    write.side_effect = lambda *args, **kwargs: thermometer.send(
        synthetic_probe(24, alarm=70)
    )
    await _set(hass, 70)
    write.assert_awaited_once()
    characteristic, command = write.await_args.args
    expected = thermometer.client.services.get_characteristic(
        COMMAND_CHARACTERISTIC_UUID
    )
    assert characteristic is expected
    assert command[7] == 120
    assert write.await_args.kwargs == {"response": False}
    state = hass.states.get(ALARM)
    assert state is not None
    assert state.state == "70"

    await _set(hass, 70)
    write.assert_awaited_once()


async def test_no_confirmation(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    """The command is not repeated, and the old value stays."""
    with (
        patch("custom_components.sobczyk_cs5225.coordinator.ALARM_CONFIRM_TIMEOUT", 0),
        pytest.raises(HomeAssistantError, match="did not confirm"),
    ):
        await _set(hass, 70)
    thermometer.client.write_gatt_char.assert_awaited_once()
    state = hass.states.get(ALARM)
    assert state is not None
    assert state.state == "52"


async def test_failed_write(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    thermometer.client.write_gatt_char.side_effect = BleakError
    with pytest.raises(HomeAssistantError, match="did not confirm"):
        await _set(hass, 70)


async def test_unknown_layout_is_never_written_to(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    thermometer.client.services.get_characteristic(
        COMMAND_CHARACTERISTIC_UUID
    ).service_uuid = "f000ffc0-0451-4000-b000-000000000000"
    with pytest.raises(HomeAssistantError):
        await _set(hass, 70)
    thermometer.client.write_gatt_char.assert_not_called()


async def test_not_connected(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    coordinator = loaded.runtime_data.thermometer
    client = thermometer.client
    coordinator.set_connection_enabled(False)
    await wait_for(lambda: not coordinator.connection.connected)
    state = hass.states.get(ALARM)
    assert state is not None
    assert state.state == "unavailable"
    with pytest.raises(HomeAssistantError):
        await coordinator.async_set_alarm_temperature(70)
    with pytest.raises(BleakError):
        await coordinator.connection.async_send_command(b"")
    client.write_gatt_char.assert_not_called()
