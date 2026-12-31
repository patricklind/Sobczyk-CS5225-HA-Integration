"""Tests for setting the alarm on the base. The thermometer is simulated."""

from unittest.mock import patch

from bleak.exc import BleakError
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import TemperatureConverter
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sobczyk_cs5225.models import BaseFrame, ProbeFrame
from custom_components.sobczyk_cs5225.protocol import (
    COMMAND_CHARACTERISTIC_UUID,
    build_alarm_command,
    build_base_command,
    decode_frame,
)

from .common import (
    FakeThermometer,
    advertise,
    synthetic_frame,
    synthetic_probe,
    wait_for,
)

SOUND = "switch.sobczyk_cs5225_5301_alarm_sound_on_base"
ALARM = "number.sobczyk_cs5225_5301_alarm_temperature_on_base"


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
    thermometer.accept_alarms()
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
        patch(
            "custom_components.sobczyk_cs5225.coordinator.COMMAND_CONFIRM_TIMEOUT", 0
        ),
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
    with pytest.raises(HomeAssistantError):
        await coordinator.async_set_sound(True)
    client.write_gatt_char.assert_not_called()


UNIT = "select.sobczyk_cs5225_5301_display_unit_on_base"
STOP = "button.sobczyk_cs5225_5301_stop_alarm_on_base"
COOKING = "sobczyk_cs5225_5301_cooking_helper"


def _base(status: int) -> BaseFrame:
    return BaseFrame(timer_seconds=300, battery_raw=187, status=status, probe_count=1)


def _state(hass: HomeAssistant, entity_id: str) -> str:
    state = hass.states.get(entity_id)
    assert state is not None, entity_id
    return state.state


def test_base_command_matches_the_published_examples() -> None:
    """The examples are in the FramesTest of Coffee0297/open-meat-probe."""
    on, off = "CCAA0A0F012C0002004C", "CCAA0A0F012C0000004E"
    assert build_base_command(_base(0), sound_on=True) == bytes.fromhex(on)
    assert build_base_command(_base(2), sound_on=False) == bytes.fromhex(off)
    assert build_base_command(_base(0x48), stop_alarm=True) == bytes.fromhex(off)


def test_base_command_keeps_the_other_settings() -> None:
    assert build_base_command(_base(0x7F), sound_on=False)[7] == 0x49
    assert build_base_command(_base(0x7D), sound_on=True)[7] == 0x4B
    assert build_base_command(_base(0x4A), fahrenheit=True)[7] == 0x4B
    assert build_base_command(_base(0x4B), fahrenheit=False)[7] == 0x4A
    assert build_base_command(_base(0x4B), stop_alarm=True)[7] == 0x03


async def test_base_settings(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    write = thermometer.client.write_gatt_char

    def _accept(_: object, command: bytes, **kwargs: object) -> None:
        payload = command[4:6] + bytes((187, command[7], 1))
        thermometer.send(synthetic_frame(0x0F, payload))

    async def _call(action: str, entity_id: str, **data: str) -> None:
        domain, name = action.split(".")
        await hass.services.async_call(
            domain, name, {"entity_id": entity_id, **data}, blocking=True
        )

    write.side_effect = _accept
    assert (_state(hass, SOUND), _state(hass, UNIT)) == ("off", "celsius")
    await _call("switch.turn_on", SOUND)
    await _call("switch.turn_on", SOUND)
    await _call("select.select_option", UNIT, option="fahrenheit")
    assert (_state(hass, SOUND), _state(hass, UNIT)) == ("on", "fahrenheit")
    await _call("switch.turn_off", SOUND)
    assert (_state(hass, SOUND), _state(hass, UNIT)) == ("off", "fahrenheit")
    assert write.await_count == 3

    assert _state(hass, STOP) == "unavailable"
    thermometer.send(synthetic_frame(0x0F, bytes((0, 9, 169, 0x4A, 1))))
    assert _state(hass, STOP) == "unknown"
    await _call("button.press", STOP)
    assert write.await_count == 4
    assert _state(hass, STOP) == "unavailable"
    assert _state(hass, SOUND) == "on"


async def _select_preset(hass: HomeAssistant, option: str) -> None:
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": f"select.{COOKING}_cooking_preset", "option": option},
        blocking=True,
    )


async def test_target_sets_the_alarm(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    write = thermometer.client.write_gatt_char
    thermometer.accept_alarms()
    await _select_preset(hass, "poultry")
    assert _state(hass, ALARM) == "74"
    target = f"number.{COOKING}_target_temperature"
    await hass.services.async_call(
        "number", "set_value", {"entity_id": target, "value": 58}, blocking=True
    )
    assert _state(hass, ALARM) == "58"
    assert write.await_count == 2
    thermometer.send(synthetic_probe(24, alarm=60))
    await _select_preset(hass, "custom")
    assert write.await_count == 2


async def test_target_without_confirmation(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    with (
        patch(
            "custom_components.sobczyk_cs5225.coordinator.COMMAND_CONFIRM_TIMEOUT", 0
        ),
        pytest.raises(HomeAssistantError, match="did not confirm"),
    ):
        await _select_preset(hass, "poultry")
    thermometer.client.write_gatt_char.assert_awaited_once()
    assert float(_state(hass, f"number.{COOKING}_target_temperature")) == 74


async def test_target_chosen_without_a_connection(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    """It is not sent by itself later, but the button can send it."""
    button = f"button.{COOKING}_use_target_as_alarm_on_base"
    connection = loaded.runtime_data.thermometer.connection
    connection.set_enabled(False)
    await wait_for(lambda: not connection.connected)
    await _select_preset(hass, "fish")
    assert _state(hass, button) == "unavailable"

    connection.set_enabled(True)
    advertise(hass)
    await wait_for(lambda: loaded.runtime_data.thermometer.probe_fresh)
    await hass.async_block_till_done()
    write = thermometer.client.write_gatt_char
    write.assert_not_called()
    thermometer.accept_alarms()
    await hass.services.async_call(
        "button", "press", {"entity_id": button}, blocking=True
    )
    write.assert_awaited_once()
    assert _state(hass, ALARM) == "63"


@pytest.mark.parametrize(("fahrenheit", "alarm"), [(160, 72), (165, 74), (140, 60)])
async def test_target_in_fahrenheit_is_never_rounded_down(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    thermometer: FakeThermometer,
    fahrenheit: int,
    alarm: int,
) -> None:
    thermometer.accept_alarms()
    runtime = loaded.runtime_data
    assert runtime.cooking is not None
    celsius = TemperatureConverter.convert(fahrenheit, "°F", "°C")
    await runtime.cooking.async_set_target(lambda tracker: tracker.set_target(celsius))
    assert runtime.thermometer.data.probe.alarm_temperature == alarm
    # The base and the target agree on when the meat is done.
    runtime.cooking.async_apply(lambda tracker: tracker.start(dt_util.utcnow()))
    thermometer.send(synthetic_probe(alarm, alarm=alarm))
    assert runtime.cooking.data.target_reached
