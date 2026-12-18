"""Buttons for Steak Timer: start, next step, pause/resume, stop."""

from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Any

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SteakTimerConfigEntry
from .coordinator import SteakTimer
from .entity import SteakTimerEntity

BUTTONS: dict[str, Callable[[SteakTimer], Coroutine[Any, Any, None]]] = {
    "start": lambda t: t.async_start(),
    "next_step": lambda t: t.async_next_step(),
    "pause_resume": lambda t: t.async_pause_resume(),
    "stop": lambda t: t.async_stop(),
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SteakTimerConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Steak Timer buttons."""
    timer = entry.runtime_data
    async_add_entities(SteakButton(timer, key) for key in BUTTONS)


class SteakButton(SteakTimerEntity, ButtonEntity):
    """A control button."""

    async def async_press(self) -> None:
        """Handle the press."""
        assert self.translation_key is not None
        await BUTTONS[self.translation_key](self.timer)
