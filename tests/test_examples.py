"""Check the examples and blueprints against a loaded integration."""

from pathlib import Path
import re

from homeassistant.components.automation.config import (
    AUTOMATION_BLUEPRINT_SCHEMA,
    async_validate_config_item,
)
from homeassistant.components.blueprint.models import Blueprint, BlueprintInputs
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util.yaml import load_yaml_dict, parse_yaml
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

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
async def test_danish_dashboard(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    text = (EXAMPLES / "dashboard.da.yaml").read_text(encoding="utf-8")
    assert parse_yaml(text)
    english = (EXAMPLES / "dashboard.yaml").read_text(encoding="utf-8")
    used = set(ENTITY.findall(text))
    assert len(used) == len(set(ENTITY.findall(english)))
    assert used <= _enabled_entities(hass, entry)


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
