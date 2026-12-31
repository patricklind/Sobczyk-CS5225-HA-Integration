"""Tests for the config and options flows."""

from bleak.exc import BleakError
from homeassistant.config_entries import SOURCE_BLUETOOTH, SOURCE_USER
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.sobczyk_cs5225 import config_flow
from custom_components.sobczyk_cs5225.const import DOMAIN

from .common import (
    ADDRESS,
    OTHER_ADDRESS,
    FakeThermometer,
    advertise,
    service_info,
    wait_for,
)


@pytest.fixture(autouse=True)
def _short_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config_flow, "VALIDATION_TIMEOUT", 0.01)


async def test_discovery_starts_from_an_advertisement(
    hass: HomeAssistant, thermometer: FakeThermometer
) -> None:
    advertise(hass)
    # Home Assistant starts the flow in a background task.
    await wait_for(lambda: bool(hass.config_entries.flow.async_progress()))
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_BLUETOOTH]


@pytest.mark.parametrize(
    "info",
    [
        service_info(name="CHEFBBQ"),
        service_info(name="BBQ"),
        service_info(connectable=False),
    ],
)
async def test_other_devices_are_not_discovered(
    hass: HomeAssistant, thermometer: FakeThermometer, info: object
) -> None:
    advertise(hass, info)  # type: ignore[arg-type]
    await hass.async_block_till_done()
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)


async def test_bluetooth_flow(
    hass: HomeAssistant, thermometer: FakeThermometer
) -> None:
    advertise(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info()
    )
    if result["type"] is FlowResultType.ABORT:
        # Home Assistant already started the flow from the advertisement.
        (progress,) = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
        flow_id = progress["flow_id"]
    else:
        flow_id = result["flow_id"]
    result = await hass.config_entries.flow.async_configure(flow_id, {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_ADDRESS: ADDRESS}
    assert result["title"] == "Sobczyk CS5225 5301"
    assert result["result"].unique_id == ADDRESS


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"error": BleakError("failed")}, "cannot_connect"),
        ({"error": TimeoutError()}, "cannot_connect"),
        ({"error": ValueError("surprise")}, "unknown"),
        ({"has_characteristic": False}, "unsupported_protocol"),
        ({"on_subscribe": [b"\x01\x02"]}, "unsupported_protocol"),
        ({"on_subscribe": []}, "no_data"),
    ],
)
async def test_user_flow_recovers_from_errors(
    hass: HomeAssistant,
    thermometer: FakeThermometer,
    change: dict[str, object],
    error: str,
) -> None:
    advertise(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM

    working = {key: getattr(thermometer, key) for key in change}
    for key, value in change.items():
        setattr(thermometer, key, value)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_ADDRESS: ADDRESS}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    for key, value in working.items():
        setattr(thermometer, key, value)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_ADDRESS: ADDRESS}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.parametrize(
    ("info", "reason"),
    [
        (None, "no_devices_found"),
        (service_info(name="CHEFBBQ"), "no_devices_found"),
        (service_info(connectable=False), "not_connectable"),
    ],
)
async def test_user_flow_without_a_usable_device(
    hass: HomeAssistant, thermometer: FakeThermometer, info: object, reason: str
) -> None:
    if info is not None:
        advertise(hass, info)  # type: ignore[arg-type]
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason


async def test_duplicates_are_refused(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info()
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_wrong_name_is_refused(
    hass: HomeAssistant, thermometer: FakeThermometer
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_BLUETOOTH},
        data=service_info(OTHER_ADDRESS, "CHEFBBQ"),
    )
    assert result["reason"] == "not_supported"


async def test_options_reload_the_entry(
    hass: HomeAssistant, loaded: MockConfigEntry, thermometer: FakeThermometer
) -> None:
    assert loaded.runtime_data.cooking is not None
    result = await hass.config_entries.options.async_init(loaded.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"cooking_enabled": False, "connection_timeout": 45, "stale_after": 60},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert loaded.options["stale_after"] == 60
    assert loaded.runtime_data.cooking is None
    await wait_for(lambda: loaded.runtime_data.thermometer.connection.connected)


async def test_disconnection_while_checking_is_a_failed_connection(
    hass: HomeAssistant,
    thermometer: FakeThermometer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config_flow, "VALIDATION_TIMEOUT", 60)
    thermometer.on_subscribe = []
    advertise(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    check = hass.async_create_task(
        hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ADDRESS: ADDRESS}
        )
    )
    await wait_for(
        lambda: bool(thermometer.clients) and thermometer.client.start_notify.called
    )
    thermometer.drop()
    result = await check
    assert result["errors"] == {"base": "cannot_connect"}


async def test_the_log_does_not_show_the_address(
    hass: HomeAssistant, thermometer: FakeThermometer, caplog: pytest.LogCaptureFixture
) -> None:
    thermometer.error = BleakError(f"{ADDRESS}: failed to connect")
    advertise(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_ADDRESS: ADDRESS}
    )
    (record,) = (item for item in caplog.records if item.levelname == "WARNING")
    assert "(address): failed to connect" in record.getMessage()
    assert ADDRESS not in record.getMessage()
