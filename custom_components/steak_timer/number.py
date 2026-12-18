"""Number entity for Steak Timer: steak thickness."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SteakTimerConfigEntry
from .const import CONF_THICKNESS
from .entity import SteakTimerEntity
from .guide import MAX_THICKNESS_MM, MIN_THICKNESS_MM


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SteakTimerConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the thickness number."""
    async_add_entities([ThicknessNumber(entry.runtime_data, CONF_THICKNESS)])


class ThicknessNumber(SteakTimerEntity, NumberEntity):
    """Steak thickness in millimetres."""

    _attr_device_class = NumberDeviceClass.DISTANCE
    _attr_native_unit_of_measurement = UnitOfLength.MILLIMETERS
    _attr_native_min_value = MIN_THICKNESS_MM
    _attr_native_max_value = MAX_THICKNESS_MM
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    @property
    def native_value(self) -> float | None:
        """Return the thickness."""
        return self.timer.settings.get(CONF_THICKNESS)

    async def async_set_native_value(self, value: float) -> None:
        """Set the thickness."""
        self.timer.set_setting(CONF_THICKNESS, value)
