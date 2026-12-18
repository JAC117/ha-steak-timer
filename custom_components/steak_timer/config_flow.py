"""Config and options flow for Steak Timer."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import CONF_NOTIFY_SERVICE, CONF_PROBE_ENTITY, DEFAULT_NAME, DOMAIN


class SteakTimerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a steak timer."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for a name."""
        if user_input is not None:
            name = user_input[CONF_NAME].strip() or DEFAULT_NAME
            self._async_abort_entries_match({CONF_NAME: name})
            return self.async_create_entry(title=name, data={CONF_NAME: name})

        default = DEFAULT_NAME
        if self._async_current_entries():
            default = f"{DEFAULT_NAME} {len(self._async_current_entries()) + 1}"
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_NAME, default=default): str}),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Options: notifications and meat probe."""
        return SteakTimerOptionsFlow()


class SteakTimerOptionsFlow(OptionsFlow):
    """Notifications and meat probe."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the options form."""
        errors: dict[str, str] = {}
        if user_input is not None:
            options: dict[str, Any] = {}
            notify = (user_input.get(CONF_NOTIFY_SERVICE) or "").strip()
            if notify:
                if "." not in notify:
                    notify = f"notify.{notify}"
                domain, service = notify.split(".", 1)
                if self.hass.services.has_service(domain, service):
                    options[CONF_NOTIFY_SERVICE] = notify
                else:
                    errors[CONF_NOTIFY_SERVICE] = "invalid_notify_service"
            if probe := user_input.get(CONF_PROBE_ENTITY):
                options[CONF_PROBE_ENTITY] = probe
            if not errors:
                return self.async_create_entry(data=options)

        current = user_input if user_input is not None else self.config_entry.options
        notify_services = sorted(
            f"notify.{name}" for name in self.hass.services.async_services().get("notify", {})
        )
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_NOTIFY_SERVICE,
                    description={"suggested_value": current.get(CONF_NOTIFY_SERVICE)},
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=notify_services,
                        custom_value=True,
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(
                    CONF_PROBE_ENTITY,
                    description={"suggested_value": current.get(CONF_PROBE_ENTITY)},
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(
                        domain="sensor", device_class=SensorDeviceClass.TEMPERATURE
                    )
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
