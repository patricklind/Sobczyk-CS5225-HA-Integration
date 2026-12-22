"""Fixtures for the tests."""

from collections.abc import Generator
from unittest.mock import patch

from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sobczyk_cs5225.const import DOMAIN

from .common import ADDRESS, FakeThermometer, advertise, wait_for

PACKAGE = "custom_components.sobczyk_cs5225"


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration from this repository."""


@pytest.fixture
def thermometer(enable_bluetooth: None) -> Generator[FakeThermometer]:
    """Replace the Bluetooth connection, and retry without real waiting."""
    fake = FakeThermometer()
    with (
        patch(f"{PACKAGE}.bluetooth.establish_connection", fake.establish_connection),
        patch(f"{PACKAGE}.bluetooth.retry_delay", return_value=0),
        patch(f"{PACKAGE}.async_scanner_count", return_value=1),
        patch(
            "homeassistant.components.bluetooth.async_request_active_scan",
            return_value=None,
        ),
    ):
        yield fake


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """Return a config entry."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Sobczyk CS5225 5301",
        unique_id=ADDRESS,
        data={CONF_ADDRESS: ADDRESS},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def loaded(
    hass: HomeAssistant, entry: MockConfigEntry, thermometer: FakeThermometer
) -> MockConfigEntry:
    """Return a set up entry with a connected thermometer."""
    advertise(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await wait_for(lambda: entry.runtime_data.thermometer.data.probe is not None)
    await hass.async_block_till_done()
    return entry
