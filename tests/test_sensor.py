"""Tests for the entities."""

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .common import FakeThermometer, synthetic_frame, synthetic_probe, wait_for

DEVICE = "sobczyk_cs5225_5301"
COOKING = f"{DEVICE}_cooking_helper"


def _state(hass: HomeAssistant, entity_id: str) -> str:
    state = hass.states.get(entity_id)
    assert state is not None, entity_id
    return state.state


async def _call(
    hass: HomeAssistant, action: str, entity_id: str, **data: object
) -> None:
    domain, name = action.split(".")
    await hass.services.async_call(
        domain, name, {"entity_id": entity_id, **data}, blocking=True
    )


async def test_initial_states(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    assert _state(hass, f"sensor.{DEVICE}_meat_temperature") == "24"
    assert _state(hass, f"number.{DEVICE}_alarm_temperature_on_base") == "52"
    assert _state(hass, f"sensor.{DEVICE}_probe_battery") == "full"
    assert _state(hass, f"sensor.{DEVICE}_base_battery") == "full"
    assert _state(hass, f"binary_sensor.{DEVICE}_connected") == "on"
    assert _state(hass, f"binary_sensor.{DEVICE}_probe_signal") == "on"
    assert _state(hass, f"binary_sensor.{DEVICE}_alarm_sounding") == "off"
    assert _state(hass, f"switch.{DEVICE}_bluetooth_connection") == "on"
    assert _state(hass, f"button.{DEVICE}_retry_connection") == "unavailable"


async def test_unconfirmed_entities_are_disabled(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    disabled = {
        entity.unique_id.partition("_")[2]
        for entity in er.async_entries_for_config_entry(
            er.async_get(hass), loaded.entry_id
        )
        if entity.disabled
    }
    assert disabled == {
        "alarm_reached",
        "base_timer",
        "base_timer_running",
        "last_communication",
        "probe_battery_low",
        "probe_pairing",
        "signal_strength",
    }


async def test_unique_ids(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    entities = er.async_entries_for_config_entry(er.async_get(hass), loaded.entry_id)
    assert len({entity.unique_id for entity in entities}) == len(entities) == 31


async def test_lost_probe_signal_hides_the_temperature(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    thermometer.send(synthetic_probe(24, status=0x0C))
    assert _state(hass, f"sensor.{DEVICE}_meat_temperature") == "unknown"
    assert _state(hass, f"binary_sensor.{DEVICE}_probe_signal") == "off"


async def test_alarm_sounding(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    thermometer.send(synthetic_frame(0x0F, bytes((0, 9, 169, 0x4A, 1))))
    assert _state(hass, f"binary_sensor.{DEVICE}_alarm_sounding") == "on"


async def test_availability_follows_the_connection(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    connection = loaded.runtime_data.thermometer.connection
    thermometer.drop()
    await wait_for(lambda: not connection.connected)
    assert _state(hass, f"sensor.{DEVICE}_meat_temperature") == "unavailable"
    assert _state(hass, f"sensor.{DEVICE}_base_battery") == "unavailable"
    assert _state(hass, f"binary_sensor.{DEVICE}_connected") == "off"
    assert _state(hass, f"number.{COOKING}_target_temperature") == "unknown"
    assert _state(hass, f"button.{DEVICE}_retry_connection") == "unknown"
    await _call(hass, "button.press", f"button.{DEVICE}_retry_connection")


async def test_bluetooth_switch(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    entity_id = f"switch.{DEVICE}_bluetooth_connection"
    connection = loaded.runtime_data.thermometer.connection
    await _call(hass, "switch.turn_off", entity_id)
    assert _state(hass, entity_id) == "off"
    await wait_for(lambda: not connection.connected)
    await _call(hass, "switch.turn_on", entity_id)
    assert _state(hass, entity_id) == "on"


@pytest.mark.parametrize(
    ("preset", "target"), [("poultry", "74"), ("ground_meat", "72"), ("fish", "63")]
)
async def test_preset_sets_the_target(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    thermometer: FakeThermometer,
    preset: str,
    target: str,
) -> None:
    thermometer.accept_alarms()
    await _call(
        hass, "select.select_option", f"select.{COOKING}_cooking_preset", option=preset
    )
    assert _state(hass, f"select.{COOKING}_cooking_preset") == preset
    number = f"number.{COOKING}_target_temperature"
    assert float(_state(hass, number)) == float(target)
    await _call(hass, "number.set_value", number, value=55)
    assert _state(hass, f"select.{COOKING}_cooking_preset") == "custom"


async def test_cooking_session(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    session = f"switch.{COOKING}_cooking_session"
    reached = f"binary_sensor.{COOKING}_target_reached"
    thermometer.accept_alarms()
    await _call(
        hass, "number.set_value", f"number.{COOKING}_target_temperature", value=60
    )
    await _call(hass, "switch.turn_on", session)
    thermometer.send(synthetic_probe(20))
    thermometer.send(synthetic_probe(40))
    assert _state(hass, f"sensor.{COOKING}_cooking_progress") == "50"
    assert _state(hass, reached) == "off"
    thermometer.send(synthetic_probe(60))
    assert _state(hass, reached) == "on"
    assert _state(hass, f"sensor.{COOKING}_session_minimum") == "20"
    assert _state(hass, f"sensor.{COOKING}_session_maximum") == "60"

    await _call(hass, "switch.turn_off", session)
    thermometer.send(synthetic_probe(70))
    assert _state(hass, session) == "off"
    assert _state(hass, f"sensor.{COOKING}_session_maximum") == "60"

    await _call(hass, "button.press", f"button.{COOKING}_reset_cooking_session")
    assert _state(hass, reached) == "off"
    assert _state(hass, f"sensor.{COOKING}_session_maximum") == "unknown"
    # Only the target is sent, not the session.
    thermometer.client.write_gatt_char.assert_awaited_once()
