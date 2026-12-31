"""Check the examples and blueprints against a loaded integration."""

from datetime import timedelta
from pathlib import Path
import re
from typing import Any

from homeassistant.components.automation.config import (
    AUTOMATION_BLUEPRINT_SCHEMA,
    async_validate_config_item,
)
from homeassistant.components.blueprint.models import Blueprint, BlueprintInputs
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.yaml import load_yaml_dict, parse_yaml
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.sobczyk_cs5225.cooking import CookingTracker

from .common import (
    BASE_FRAME,
    PROBE_FRAME,
    FakeThermometer,
    advertise,
    synthetic_frame,
    wait_for,
)

ROOT = Path(__file__).parent.parent
EXAMPLES = ROOT / "examples"
BLUEPRINTS = sorted((ROOT / "blueprints").rglob("*.yaml"))
PREFIX = "sobczyk_cs5225_5301"
ENTITY = re.compile(rf"\b[a-z_]+\.{PREFIX}\w*")


def _enabled_entities(hass: HomeAssistant, entry: MockConfigEntry) -> set[str]:
    return {
        item.entity_id
        for item in er.async_entries_for_config_entry(
            er.async_get(hass), entry.entry_id
        )
        if item.disabled_by is None
    }


@pytest.mark.parametrize(
    "name",
    [
        "dashboard.yaml",
        "dashboard-mushroom.yaml",
        "dashboard-apexcharts.yaml",
        "automations.yaml",
    ],
)
async def test_examples_use_entities_that_exist(
    hass: HomeAssistant, loaded: MockConfigEntry, name: str
) -> None:
    text = (EXAMPLES / name).read_text(encoding="utf-8")
    assert parse_yaml(text)
    used = set(ENTITY.findall(text))
    assert used
    assert used <= _enabled_entities(hass, loaded)


@pytest.fixture
def danish(hass: HomeAssistant) -> None:
    """Set the language before anything is loaded: it decides the entity IDs."""
    hass.config.language = "da"


@pytest.mark.usefixtures("danish", "loaded")
async def test_entity_ids_are_english(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """There is only an English translation, so the examples fit every language."""
    text = (EXAMPLES / "dashboard.yaml").read_text(encoding="utf-8")
    assert set(ENTITY.findall(text)) <= _enabled_entities(hass, entry)


async def test_automations_are_valid(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    assert await async_setup_component(hass, "automation", {})
    automations = parse_yaml((EXAMPLES / "automations.yaml").read_text())
    assert isinstance(automations, list)
    for index, automation in enumerate(automations):
        config = await async_validate_config_item(hass, str(index), automation)
        assert config is not None
        assert config.validation_error is None, automation["alias"]


@pytest.mark.parametrize("path", BLUEPRINTS, ids=lambda path: path.stem)
async def test_blueprints_are_valid(
    hass: HomeAssistant, loaded: MockConfigEntry, path: Path
) -> None:
    assert await async_setup_component(hass, "automation", {})
    blueprint = Blueprint(
        load_yaml_dict(path),
        expected_domain="automation",
        schema=AUTOMATION_BLUEPRINT_SCHEMA,
    )
    values = {
        "target_reached": f"binary_sensor.{PREFIX}_cooking_helper_target_reached",
        "session": f"switch.{PREFIX}_cooking_helper_cooking_session",
        "connected": f"binary_sensor.{PREFIX}_connected",
        "probe_signal": f"binary_sensor.{PREFIX}_probe_signal",
        "batteries": [f"sensor.{PREFIX}_probe_battery"],
        "actions": [
            {"action": "persistent_notification.create", "data": {"message": "x"}}
        ],
    }
    inputs = BlueprintInputs(
        blueprint,
        {
            "use_blueprint": {
                "path": path.name,
                "input": {
                    key: values[key] for key in blueprint.inputs if key in values
                },
            }
        },
    )
    inputs.validate()
    config = await async_validate_config_item(
        hass, path.stem, {"alias": path.stem, **inputs.async_substitute()}
    )
    assert config is not None
    assert config.validation_error is None


def _example(name: str, *, wait: bool = False) -> dict[str, Any]:
    """Return an example that calls a test action, by default without waiting."""
    automations = parse_yaml((EXAMPLES / "automations.yaml").read_text())
    assert isinstance(automations, list)
    (automation,) = (item for item in automations if item["alias"].endswith(name))
    for trigger in automation["triggers"]:
        if not wait:
            trigger.pop("for", None)
    return {**automation, "actions": [{"action": "test.notify"}]}


async def _reconnect(
    hass: HomeAssistant, entry: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    connection = entry.runtime_data.thermometer.connection
    thermometer.drop()
    await wait_for(lambda: not connection.connected)
    await hass.async_block_till_done()
    advertise(hass)
    await wait_for(lambda: connection.connected)
    await hass.async_block_till_done()


async def test_low_battery_is_not_repeated_after_reconnections(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    calls = async_mock_service(hass, "test", "notify")
    assert await async_setup_component(
        hass, "automation", {"automation": _example("low battery")}
    )
    low = synthetic_frame(0x01, bytes((74, 50, 0, 127, 4)))
    thermometer.on_subscribe = [BASE_FRAME, low]
    thermometer.send(low)
    await hass.async_block_till_done()
    assert len(calls) == 1
    await _reconnect(hass, loaded, thermometer)
    await _reconnect(hass, loaded, thermometer)
    assert len(calls) == 1
    # Charged and low again is news.
    thermometer.send(PROBE_FRAME)
    await hass.async_block_till_done()
    thermometer.send(low)
    await hass.async_block_till_done()
    assert len(calls) == 2


async def test_low_battery_is_told_when_it_is_low_from_the_start(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    calls = async_mock_service(hass, "test", "notify")
    assert await async_setup_component(
        hass, "automation", {"automation": _example("low battery")}
    )
    low = synthetic_frame(0x01, bytes((74, 50, 0, 127, 4)))
    thermometer.on_subscribe = [BASE_FRAME, low]
    await _reconnect(hass, loaded, thermometer)
    assert len(calls) == 1


async def test_probe_lost_during_a_reconnection_is_told(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    calls = async_mock_service(hass, "test", "notify")
    assert await async_setup_component(
        hass, "automation", {"automation": _example("probe disconnected")}
    )
    runtime = loaded.runtime_data
    assert runtime.cooking is not None
    runtime.cooking.async_apply(lambda tracker: tracker.start(dt_util.utcnow()))
    await hass.async_block_till_done()
    lost = synthetic_frame(0x01, bytes((74, 158, 0, 127, 0x08)))
    thermometer.on_subscribe = [BASE_FRAME, lost]
    await _reconnect(hass, loaded, thermometer)
    assert len(calls) == 1


async def test_reset_session_is_not_told_as_completed(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    calls = async_mock_service(hass, "test", "notify")
    assert await async_setup_component(
        hass, "automation", {"automation": _example("session completed", wait=True)}
    )
    cooking = loaded.runtime_data.cooking
    assert cooking is not None
    for end, expected in (
        (CookingTracker.reset, 0),
        (lambda tracker: tracker.stop(dt_util.utcnow()), 1),
    ):
        cooking.async_apply(lambda tracker: tracker.start(dt_util.utcnow()))
        await hass.async_block_till_done()
        cooking.async_apply(end)
        await hass.async_block_till_done()
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=3))
        await hass.async_block_till_done()
        assert len(calls) == expected
