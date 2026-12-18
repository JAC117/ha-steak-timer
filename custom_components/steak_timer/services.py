"""Actions (services) for Steak Timer."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .const import (
    ATTR_CONFIG_ENTRY_ID,
    CONF_CUT,
    CONF_DONENESS,
    CONF_FLIP_STYLE,
    CONF_METHOD,
    CONF_THICKNESS,
    DOMAIN,
    SERVICE_NEXT_STEP,
    SERVICE_PAUSE_RESUME,
    SERVICE_START,
    SERVICE_STOP,
)
from .coordinator import SETTING_CHOICES, SteakTimer
from .guide import MAX_THICKNESS_MM, MIN_THICKNESS_MM

BASE_SCHEMA = vol.Schema({vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string})

START_SCHEMA = BASE_SCHEMA.extend(
    {
        vol.Optional(CONF_CUT): vol.In(SETTING_CHOICES[CONF_CUT]),
        vol.Optional(CONF_DONENESS): vol.In(SETTING_CHOICES[CONF_DONENESS]),
        vol.Optional(CONF_METHOD): vol.In(SETTING_CHOICES[CONF_METHOD]),
        vol.Optional(CONF_FLIP_STYLE): vol.In(SETTING_CHOICES[CONF_FLIP_STYLE]),
        vol.Optional(CONF_THICKNESS): vol.All(
            vol.Coerce(int), vol.Range(min=MIN_THICKNESS_MM, max=MAX_THICKNESS_MM)
        ),
    }
)


@callback
def _get_timer(hass: HomeAssistant, call: ServiceCall) -> SteakTimer:
    """Find the timer an action is aimed at."""
    if entry_id := call.data.get(ATTR_CONFIG_ENTRY_ID):
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
            raise ServiceValidationError(f"No loaded steak timer with id {entry_id}.")
        return entry.runtime_data
    loaded = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED
    ]
    if not loaded:
        raise ServiceValidationError("No steak timer is set up.")
    if len(loaded) > 1:
        raise ServiceValidationError(
            "You have more than one steak timer. Choose one with config_entry_id."
        )
    return loaded[0].runtime_data


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""

    async def start(call: ServiceCall) -> None:
        overrides = {
            key: call.data[key]
            for key in (CONF_CUT, CONF_DONENESS, CONF_METHOD, CONF_FLIP_STYLE, CONF_THICKNESS)
            if key in call.data
        }
        await _get_timer(hass, call).async_start(overrides)

    def simple(method: Callable[[SteakTimer], Awaitable[None]]):
        async def handler(call: ServiceCall) -> None:
            await method(_get_timer(hass, call))

        return handler

    hass.services.async_register(DOMAIN, SERVICE_START, start, schema=START_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_NEXT_STEP, simple(SteakTimer.async_next_step), schema=BASE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_PAUSE_RESUME, simple(SteakTimer.async_pause_resume), schema=BASE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_STOP, simple(SteakTimer.async_stop), schema=BASE_SCHEMA
    )
