"""Base entity for Steak Timer."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .coordinator import SteakTimer


class SteakTimerEntity(Entity):
    """An entity that belongs to one steak timer device."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, timer: SteakTimer, key: str) -> None:
        """Initialise the entity."""
        self.timer = timer
        self._attr_translation_key = key
        self._attr_unique_id = f"{timer.entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, timer.entry.entry_id)},
            name=timer.name,
            manufacturer="Steak Timer",
            model="Steak timer & cooking guide",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        """Subscribe to timer updates."""
        await super().async_added_to_hass()
        self.async_on_remove(self.timer.async_add_listener(self.async_write_ha_state))
