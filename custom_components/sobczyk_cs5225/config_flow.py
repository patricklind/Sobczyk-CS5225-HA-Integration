"""Config flow for the Sobczyk CS5225 integration."""

import logging
import re
from typing import Any

from bleak.exc import BleakError
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_ADDRESS, UnitOfTime
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
)
import probatio

from .bluetooth import async_validate_device
from .const import (
    ADVERTISED_NAME,
    CONF_CONNECTION_TIMEOUT,
    CONF_COOKING_ENABLED,
    CONF_STALE_AFTER,
    DEFAULT_CONNECTION_TIMEOUT,
    DEFAULT_COOKING_ENABLED,
    DEFAULT_STALE_AFTER,
    DOMAIN,
    MANUFACTURER,
    MAX_CONNECTION_TIMEOUT,
    MAX_STALE_AFTER,
    MIN_CONNECTION_TIMEOUT,
    MIN_STALE_AFTER,
    MODEL,
    VALIDATION_TIMEOUT,
)
from .exceptions import NoDataError, UnsupportedDeviceError

_LOGGER = logging.getLogger(__name__)

TITLE = f"{MANUFACTURER} {MODEL}"


def _is_supported(service_info: BluetoothServiceInfoBleak) -> bool:
    return service_info.name.upper().startswith(ADVERTISED_NAME)


def _short_address(address: str) -> str:
    return address.replace(":", "").replace("-", "")[-4:].upper()


class SobczykConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a thermometer that was discovered over Bluetooth."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._address: str | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> SobczykOptionsFlow:
        """Return the options flow."""
        return SobczykOptionsFlow()

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle a discovered thermometer."""
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        if not _is_supported(discovery_info):
            return self.async_abort(reason="not_supported")
        self._address = discovery_info.address
        self.context["title_placeholders"] = {
            "name": f"{TITLE} ({_short_address(self._address)})"
        }
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for confirmation, then check the device."""
        errors: dict[str, str] = {}
        if user_input is not None and self._address is not None:
            if (error := await self._async_validate(self._address)) is None:
                return self._create_entry(self._address)
            errors["base"] = error
        self._set_confirm_only()
        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={"name": TITLE},
            errors=errors,
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user pick a thermometer in range."""
        errors: dict[str, str] = {}
        if user_input is not None:
            address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            if (error := await self._async_validate(address)) is None:
                return self._create_entry(address)
            errors["base"] = error
        else:
            await bluetooth.async_request_active_scan(self.hass)

        configured = self._async_current_ids(include_ignore=False)
        options = [
            SelectOptionDict(
                value=info.address,
                label=f"{TITLE} ({_short_address(info.address)}, {info.rssi} dBm)",
            )
            for info in bluetooth.async_discovered_service_info(
                self.hass, connectable=True
            )
            if info.address not in configured and _is_supported(info)
        ]
        if not options:
            return self.async_abort(reason=self._reason_nothing_found())
        return self.async_show_form(
            step_id="user",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_ADDRESS): SelectSelector(
                        SelectSelectorConfig(options=options)
                    )
                }
            ),
            errors=errors,
        )

    def _reason_nothing_found(self) -> str:
        """Tell an out-of-range device from one only a listening proxy hears."""
        configured = self._async_current_ids(include_ignore=False)
        if any(
            _is_supported(info) and info.address not in configured
            for info in bluetooth.async_discovered_service_info(
                self.hass, connectable=False
            )
        ):
            return "not_connectable"
        return "no_devices_found"

    async def _async_validate(self, address: str) -> str | None:
        """Return an error key, or None if the device sends the known format."""
        try:
            await async_validate_device(
                self.hass,
                address,
                TITLE,
                connect_timeout=DEFAULT_CONNECTION_TIMEOUT,
                data_timeout=VALIDATION_TIMEOUT,
            )
        except UnsupportedDeviceError:
            return "unsupported_protocol"
        except NoDataError:
            return "no_data"
        except (BleakError, TimeoutError, EOFError) as err:
            # The text of a Bluetooth error can contain the address.
            reason = re.sub(re.escape(address), "(address)", str(err), flags=re.I)
            _LOGGER.warning(
                "Could not connect to the thermometer: %s: %s",
                type(err).__name__,
                reason,
            )
            return "cannot_connect"
        except Exception:
            _LOGGER.exception("Unexpected error while checking the thermometer")
            return "unknown"
        return None

    def _create_entry(self, address: str) -> ConfigFlowResult:
        return self.async_create_entry(
            title=f"{TITLE} {_short_address(address)}", data={CONF_ADDRESS: address}
        )


def _seconds(minimum: int, maximum: int) -> probatio.All[Any]:
    return probatio.All(
        NumberSelector(
            NumberSelectorConfig(
                min=minimum,
                max=maximum,
                step=1,
                mode=NumberSelectorMode.BOX,
                unit_of_measurement=UnitOfTime.SECONDS,
            )
        ),
        probatio.Coerce(int),
    )


OPTIONS_SCHEMA = probatio.Schema(
    {
        probatio.Required(
            CONF_COOKING_ENABLED, default=DEFAULT_COOKING_ENABLED
        ): BooleanSelector(),
        probatio.Required(
            CONF_CONNECTION_TIMEOUT, default=DEFAULT_CONNECTION_TIMEOUT
        ): _seconds(MIN_CONNECTION_TIMEOUT, MAX_CONNECTION_TIMEOUT),
        probatio.Required(CONF_STALE_AFTER, default=DEFAULT_STALE_AFTER): _seconds(
            MIN_STALE_AFTER, MAX_STALE_AFTER
        ),
    }
)


class SobczykOptionsFlow(OptionsFlow):
    """Change the options of a thermometer."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show and save the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, self.config_entry.options
            ),
        )
