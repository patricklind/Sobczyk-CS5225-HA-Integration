"""Tests for setup, data handling and persistence."""

from datetime import timedelta
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.sobczyk_cs5225.const import DOMAIN
from custom_components.sobczyk_cs5225.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .common import (
    ADDRESS,
    BASE_FRAME,
    OTHER_ADDRESS,
    PROBE_FRAME,
    FakeThermometer,
    advertise,
    service_info,
    synthetic_frame,
    synthetic_probe,
    wait_for,
)


async def test_setup_while_the_thermometer_is_off(
    hass: HomeAssistant, entry: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.LOADED
    assert not thermometer.attempts
    advertise(hass)
    await wait_for(lambda: entry.runtime_data.thermometer.connection.connected)


async def test_setup_retries_without_a_connectable_adapter(
    hass: HomeAssistant, entry: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    with patch("custom_components.sobczyk_cs5225.async_scanner_count", return_value=0):
        assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_two_thermometers(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    other = MockConfigEntry(
        domain=DOMAIN,
        title="Second",
        unique_id=OTHER_ADDRESS,
        data={CONF_ADDRESS: OTHER_ADDRESS},
    )
    other.add_to_hass(hass)
    advertise(hass, service_info(OTHER_ADDRESS))
    assert await hass.config_entries.async_setup(other.entry_id)
    await wait_for(lambda: other.runtime_data.thermometer.connection.connected)

    thermometer.send(synthetic_probe(30))
    thermometer.send(synthetic_probe(80), OTHER_ADDRESS)
    assert loaded.runtime_data.thermometer.data.temperature == 30
    assert other.runtime_data.thermometer.data.temperature == 80


async def test_other_frames_do_not_change_the_reading(
    loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    coordinator = loaded.runtime_data.thermometer
    thermometer.send(synthetic_probe(99, probe=2))
    thermometer.send(synthetic_frame(0x42, bytes(5)))
    assert coordinator.data.temperature == 24
    assert coordinator.connection.statistics.unknown_frame_types == {0x42}


async def test_probe_data_expires_while_the_base_keeps_reporting(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    thermometer: FakeThermometer,
    freezer: FrozenDateTimeFactory,
) -> None:
    coordinator = loaded.runtime_data.thermometer
    freezer.tick(timedelta(seconds=100))
    thermometer.send(BASE_FRAME)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert coordinator.base_fresh
    assert not coordinator.probe_fresh
    state = hass.states.get("sensor.sobczyk_cs5225_5301_meat_temperature")
    assert state is not None
    assert state.state == "unavailable"


async def test_no_deprecated_calls(
    loaded: MockConfigEntry, caplog: pytest.LogCaptureFixture
) -> None:
    assert "Detected that custom integration" not in caplog.text


async def test_everything_is_on_one_device(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), loaded.entry_id)
    assert (device.manufacturer, device.model) == ("Sobczyk", "CS5225")
    entities = er.async_entries_for_config_entry(er.async_get(hass), loaded.entry_id)
    assert {entity.device_id for entity in entities} == {device.id}


@pytest.mark.parametrize("enabled", [True, False])
async def test_separate_cooking_device_is_merged(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    thermometer: FakeThermometer,
    enabled: bool,
) -> None:
    """An installation from before the devices were merged keeps its entities."""
    hass.config_entries.async_update_entry(entry, options={"cooking_enabled": enabled})
    devices, entities = dr.async_get(hass), er.async_get(hass)
    old = devices.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, f"{ADDRESS}_cooking")}
    )
    target = entities.async_get_or_create(
        "number",
        DOMAIN,
        f"{ADDRESS}_cooking_target",
        config_entry=entry,
        device_id=old.id,
        suggested_object_id="my_target",
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    (device,) = dr.async_entries_for_config_entry(devices, entry.entry_id)
    assert device.id != old.id
    moved = entities.async_get(target.entity_id)
    if enabled:
        assert moved is not None
        assert moved.device_id == device.id
    else:
        assert moved is None


async def test_old_alarm_sensor_is_removed(
    hass: HomeAssistant, entry: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    entities = er.async_get(hass)
    old = entities.async_get_or_create(
        "sensor", DOMAIN, f"{ADDRESS}_alarm_temperature", config_entry=entry
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entities.async_get(old.entity_id) is None


async def test_cooking_entities_go_away_with_the_option(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    hass.config_entries.async_update_entry(loaded, options={"cooking_enabled": False})
    await hass.async_block_till_done()
    entities = er.async_entries_for_config_entry(er.async_get(hass), loaded.entry_id)
    assert entities
    assert not [entity for entity in entities if "_cooking_" in entity.unique_id]
    assert hass.states.get("switch.sobczyk_cs5225_5301_bluetooth_connection")


async def test_session_survives_a_restart(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    cooking = loaded.runtime_data.cooking
    cooking.async_apply(lambda tracker: tracker.set_target(60))
    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": "switch.sobczyk_cs5225_5301_cooking_helper_cooking_session"},
        blocking=True,
    )
    thermometer.send(synthetic_probe(30))
    started = cooking.data.started_at
    assert started is not None

    assert await hass.config_entries.async_reload(loaded.entry_id)
    restored = loaded.runtime_data.cooking.data
    assert restored is not cooking.data
    assert restored.active
    assert restored.started_at == started
    assert restored.target == 60


async def test_removal_deletes_stored_state(
    hass: HomeAssistant, loaded: MockConfigEntry, hass_storage: dict[str, Any]
) -> None:
    loaded.runtime_data.thermometer.set_connection_enabled(False)
    assert await hass.config_entries.async_unload(loaded.entry_id)
    key = f"{DOMAIN}.{loaded.entry_id}"
    assert key in hass_storage
    await hass.config_entries.async_remove(loaded.entry_id)
    assert key not in hass_storage


@pytest.mark.parametrize("reverse", [False, True])
async def test_diagnostics_do_not_identify_the_device(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    thermometer: FakeThermometer,
    reverse: bool,
) -> None:
    raw = bytes.fromhex(ADDRESS.replace(":", ""))
    thermometer.send(b"\x01" + (raw[::-1] if reverse else raw) + b"\x02")
    result = await async_get_config_entry_diagnostics(hass, loaded)
    text = str(result).lower()
    assert ADDRESS.lower() not in text
    assert raw.hex() not in text
    assert raw[::-1].hex() not in text
    assert loaded.title.lower() not in text
    assert result["recent_notifications"][1]["data"] == PROBE_FRAME.hex()
    assert result["connection"]["invalid_notifications"] == 1


async def test_false_zero_after_connecting_is_dropped(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    runtime = loaded.runtime_data
    coordinator = runtime.thermometer
    assert runtime.cooking is not None
    runtime.cooking.async_apply(lambda tracker: tracker.start(dt_util.utcnow()))
    thermometer.send(synthetic_probe(21))

    thermometer.on_subscribe = [BASE_FRAME, synthetic_probe(0, alarm=77)]
    thermometer.drop()
    await wait_for(lambda: not coordinator.connection.connected)
    advertise(hass)
    await wait_for(lambda: coordinator.connection.connected)

    # The old report is not shown as current either.
    assert coordinator.base_fresh
    assert not coordinator.probe_fresh
    thermometer.send(synthetic_probe(22))
    assert coordinator.probe_fresh
    assert coordinator.data.temperature == 22
    assert runtime.cooking.data.minimum == 21


async def test_real_zero_is_shown(
    hass: HomeAssistant, entry: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    thermometer.on_subscribe = [BASE_FRAME, synthetic_probe(0)]
    advertise(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    coordinator = entry.runtime_data.thermometer
    await wait_for(lambda: coordinator.connection.connected)
    assert not coordinator.probe_fresh
    thermometer.send(synthetic_probe(0))
    assert coordinator.probe_fresh
    assert coordinator.data.temperature == 0
    # Falling to 0 °C while connected is a reading like any other.
    thermometer.send(synthetic_probe(1))
    thermometer.send(synthetic_probe(0))
    assert coordinator.data.temperature == 0


async def test_entities_can_be_updated_on_request(
    hass: HomeAssistant, loaded: MockConfigEntry, caplog: pytest.LogCaptureFixture
) -> None:
    assert await async_setup_component(hass, "homeassistant", {})
    prefix = "sensor.sobczyk_cs5225_5301"
    await hass.services.async_call(
        "homeassistant",
        "update_entity",
        {
            "entity_id": [
                f"{prefix}_meat_temperature",
                f"{prefix}_cooking_helper_cooking_duration",
            ]
        },
        blocking=True,
    )
    await hass.async_block_till_done()
    assert loaded.runtime_data.thermometer.last_update_success
    assert not [item for item in caplog.records if item.levelname == "ERROR"]
