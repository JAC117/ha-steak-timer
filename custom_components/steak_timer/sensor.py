"""Sensors for Steak Timer."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType

from . import SteakTimerConfigEntry
from .const import STATUS_DONE, STATUS_PAUSED, STATUSES
from .coordinator import SteakTimer
from .entity import SteakTimerEntity
from .guide import FLIP_STYLES, fmt_clock, fmt_temp_delta


def _status_attrs(t: SteakTimer) -> dict[str, Any]:
    plan = t.plan
    return {
        "cut": plan.cut.label,
        "doneness": plan.doneness.label,
        "method": plan.method.label,
        "thickness_mm": plan.thickness_mm,
        "flip_style": FLIP_STYLES[plan.flip_style],
        "started_at": t.started_at.isoformat() if t.started_at else None,
        "probe_entity": t.probe_entity,
        "probe_temperature": t.temp(t.probe_c),
        "waiting_for_probe": t.waiting_for_probe,
    }


def _step_value(t: SteakTimer) -> str:
    if step := t.current_step:
        return f"Paused: {step.title}" if t.status == STATUS_PAUSED else step.title
    return "Done, enjoy!" if t.status == STATUS_DONE else "Ready to start"


def _step_attrs(t: SteakTimer) -> dict[str, Any]:
    step = t.current_step
    if step:
        instruction = step.instruction
    elif t.status == STATUS_DONE:
        instruction = "Slice across the grain and enjoy. Press Stop to reset."
    else:
        instruction = t.plan.start_hint
    nxt = t.next_step
    return {
        "instruction": instruction,
        "step_number": t.step_index + 1 if t.step_index is not None else None,
        "total_steps": len(t.plan.steps),
        "next_step": nxt.title if nxt else None,
        "phase": step.phase if step else None,
        "probe_target": t.temp(step.probe_target_c) if step else None,
        "steps": [s.as_dict() for s in t.plan.steps],
    }


def _countdown_value(t: SteakTimer) -> str:
    if t.is_running:
        if t.waiting_for_probe:
            step = t.current_step
            target = t.temp(step.probe_target_c) if step else None
            return f"{t.temp(t.probe_c) or 'Probe'} → {target}"
        return fmt_clock(t.remaining_seconds)
    if t.status == STATUS_DONE:
        return "0:00"
    return fmt_clock(t.plan.total_seconds)


def _countdown_attrs(t: SteakTimer) -> dict[str, Any]:
    remaining = t.remaining_seconds if t.is_running else None
    return {"seconds_remaining": None if remaining is None else int(remaining)}


@dataclass(frozen=True, kw_only=True)
class SteakSensorDescription(SensorEntityDescription):
    """Describes a Steak Timer sensor."""

    value_fn: Callable[[SteakTimer], StateType | datetime]
    attrs_fn: Callable[[SteakTimer], dict[str, Any]] | None = None
    tick: bool = False  # update every second while running


SENSORS: tuple[SteakSensorDescription, ...] = (
    SteakSensorDescription(
        key="status",
        translation_key="status",
        device_class=SensorDeviceClass.ENUM,
        options=STATUSES,
        value_fn=lambda t: t.status,
        attrs_fn=_status_attrs,
    ),
    SteakSensorDescription(
        key="current_step",
        translation_key="current_step",
        value_fn=_step_value,
        attrs_fn=_step_attrs,
    ),
    SteakSensorDescription(
        key="countdown",
        translation_key="countdown",
        value_fn=_countdown_value,
        attrs_fn=_countdown_attrs,
        tick=True,
    ),
    SteakSensorDescription(
        key="step_ends",
        translation_key="step_ends",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda t: t.step_ends_at,
    ),
    SteakSensorDescription(
        key="finish_time",
        translation_key="finish_time",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda t: t.finish_at,
    ),
    SteakSensorDescription(
        key="pull_temperature",
        translation_key="pull_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=0,
        value_fn=lambda t: t.plan.pull_c,
        attrs_fn=lambda t: {
            "label": t.plan.pull_label,
            "final_temperature": t.plan.temp(t.plan.final_c),
            "carryover": fmt_temp_delta(t.plan.carryover_c, t.plan.fahrenheit),
        },
    ),
    SteakSensorDescription(
        key="total_time",
        translation_key="total_time",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        suggested_display_precision=0,
        value_fn=lambda t: round(t.plan.total_seconds / 60, 1),
        attrs_fn=lambda t: {
            "cook_minutes": round(t.plan.cook_seconds / 60, 1),
            "rest_minutes": round(t.plan.rest_seconds / 60, 1),
        },
    ),
    SteakSensorDescription(
        key="cooking_guide",
        translation_key="cooking_guide",
        value_fn=lambda t: t.plan.summary(),
        attrs_fn=lambda t: t.plan.as_attributes(),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SteakTimerConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Steak Timer sensors."""
    timer = entry.runtime_data
    async_add_entities(SteakSensor(timer, description) for description in SENSORS)


class SteakSensor(SteakTimerEntity, SensorEntity):
    """A Steak Timer sensor."""

    entity_description: SteakSensorDescription
    # Big or chatty attributes that don't belong in the history database.
    _unrecorded_attributes = frozenset(
        {
            "steps", "markdown", "prep", "tips", "warnings", "safety", "instruction",
            "look", "touch_test", "cut_notes", "method_notes", "start_hint",
            "seconds_remaining",
        }
    )

    def __init__(self, timer: SteakTimer, description: SteakSensorDescription) -> None:
        """Initialise the sensor."""
        super().__init__(timer, description.key)
        self.entity_description = description

    async def async_added_to_hass(self) -> None:
        """Subscribe to the countdown tick if needed."""
        await super().async_added_to_hass()
        if self.entity_description.tick:
            self.async_on_remove(self.timer.async_add_tick_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> StateType | datetime:
        """Return the state."""
        return self.entity_description.value_fn(self.timer)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra attributes."""
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.timer)
