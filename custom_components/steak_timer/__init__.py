"""Steak Timer: a step-by-step steak timer and cooking guide for Home Assistant."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .coordinator import SteakTimer
from .services import async_setup_services

PLATFORMS: list[Platform] = [Platform.BUTTON, Platform.NUMBER, Platform.SELECT, Platform.SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type SteakTimerConfigEntry = ConfigEntry[SteakTimer]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the integration's actions."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SteakTimerConfigEntry) -> bool:
    """Set up a steak timer from a config entry."""
    timer = SteakTimer(hass, entry)
    await timer.async_load()
    entry.runtime_data = timer
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: SteakTimerConfigEntry) -> None:
    """Reload when options change (a running cook is saved and resumed)."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SteakTimerConfigEntry) -> bool:
    """Unload a steak timer."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_unload()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Delete stored state when a timer is removed."""
    # runtime_data is gone by now, so build a throwaway timer just to reach its store.
    await SteakTimer(hass, entry).async_remove()
