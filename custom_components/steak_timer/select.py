"""Select entities for Steak Timer: cut, doneness, method and flip style."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SteakTimerConfigEntry
from .const import CONF_CUT, CONF_DONENESS, CONF_FLIP_STYLE, CONF_METHOD
from .coordinator import SETTING_CHOICES, SteakTimer
from .entity import SteakTimerEntity

SELECTS = (CONF_CUT, CONF_DONENESS, CONF_METHOD, CONF_FLIP_STYLE)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SteakTimerConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Steak Timer selects."""
    timer = entry.runtime_data
    async_add_entities(SteakSelect(timer, key) for key in SELECTS)


class SteakSelect(SteakTimerEntity, SelectEntity):
    """Choose one of the cook settings."""

    def __init__(self, timer: SteakTimer, key: str) -> None:
        """Initialise the select."""
        super().__init__(timer, key)
        self._key = key
        self._attr_options = SETTING_CHOICES[key]

    @property
    def current_option(self) -> str | None:
        """Return the selected option."""
        return self.timer.settings.get(self._key)

    async def async_select_option(self, option: str) -> None:
        """Change the setting."""
        self.timer.set_setting(self._key, option)
