"""The Steak Timer engine: one instance per config entry.

Holds the cook settings, builds the plan, runs the step timers, watches an
optional meat probe, persists state across restarts, fires events and sends
notifications.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfTemperature,
)
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.event import (
    async_track_point_in_utc_time,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import TemperatureConverter

from .const import (
    CONF_CUT,
    CONF_DONENESS,
    CONF_FLIP_STYLE,
    CONF_METHOD,
    CONF_NOTIFY_SERVICE,
    CONF_PROBE_ENTITY,
    CONF_THICKNESS,
    DEFAULT_SETTINGS,
    DOMAIN,
    EVENT_FINISHED,
    EVENT_PROBE_WAIT,
    EVENT_STEP,
    EVENT_STOPPED,
    RUNNING_STATUSES,
    STATUS_COOKING,
    STATUS_DONE,
    STATUS_PAUSED,
    STATUS_READY,
    STATUS_RESTING,
    STORAGE_VERSION,
)
from .guide import (
    CUTS,
    DONENESS,
    FLIP_STYLES,
    MAX_THICKNESS_MM,
    METHODS,
    MIN_THICKNESS_MM,
    PHASE_REST,
    Plan,
    Step,
    build_plan,
    fmt_temp,
)

_LOGGER = logging.getLogger(__name__)

SETTING_CHOICES: dict[str, list[str]] = {
    CONF_CUT: list(CUTS),
    CONF_DONENESS: list(DONENESS),
    CONF_METHOD: list(METHODS),
    CONF_FLIP_STYLE: list(FLIP_STYLES),
}


def validate_setting(key: str, value: Any) -> Any:
    """Return a cleaned setting value, or raise ServiceValidationError."""
    if key == CONF_THICKNESS:
        try:
            mm = int(round(float(value)))
        except (TypeError, ValueError):
            raise ServiceValidationError(
                f"Thickness must be a number of millimetres, not {value!r}."
            ) from None
        if not MIN_THICKNESS_MM <= mm <= MAX_THICKNESS_MM:
            raise ServiceValidationError(
                f"Thickness must be between {MIN_THICKNESS_MM} and {MAX_THICKNESS_MM} mm."
            )
        return mm
    choices = SETTING_CHOICES.get(key)
    if choices is None:
        raise ServiceValidationError(f"Unknown setting {key!r}.")
    if value not in choices:
        raise ServiceValidationError(
            f"{value!r} isn't a valid {key.replace('_', ' ')}. Choose one of: {', '.join(choices)}."
        )
    return value


def _parse_dt(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    return dt_util.parse_datetime(value)


class SteakTimer:
    """A single steak timer."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialise the timer."""
        self.hass = hass
        self.entry = entry
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self.settings: dict[str, Any] = dict(DEFAULT_SETTINGS)
        self.plan: Plan = self._build_plan()

        self.status: str = STATUS_READY
        self.step_index: int | None = None
        self.step_ends_at: datetime | None = None
        self.started_at: datetime | None = None
        self.waiting_for_probe = False
        self.probe_c: float | None = None
        self._paused_from: str | None = None
        self._paused_remaining: float | None = None

        self._listeners: list[Callable[[], None]] = []
        self._tick_listeners: list[Callable[[], None]] = []
        self._unsub_step: CALLBACK_TYPE | None = None
        self._unsub_tick: CALLBACK_TYPE | None = None
        self._unsub_probe: CALLBACK_TYPE | None = None

    # ------------------------------------------------------------------ #
    # Properties
    # ------------------------------------------------------------------ #
    @property
    def name(self) -> str:
        """Timer name."""
        return self.entry.title

    @property
    def probe_entity(self) -> str | None:
        """Entity id of the meat probe, if configured."""
        return self.entry.options.get(CONF_PROBE_ENTITY) or None

    @property
    def notify_service(self) -> str | None:
        """Notify action, e.g. notify.mobile_app_pixel."""
        return self.entry.options.get(CONF_NOTIFY_SERVICE) or None

    @property
    def fahrenheit(self) -> bool:
        """Whether Home Assistant is set to Fahrenheit."""
        return self.hass.config.units.temperature_unit == UnitOfTemperature.FAHRENHEIT

    @property
    def is_running(self) -> bool:
        """Whether a cook is in progress (including paused)."""
        return self.status in RUNNING_STATUSES

    @property
    def current_step(self) -> Step | None:
        """The current step, if any."""
        if self.step_index is None or not 0 <= self.step_index < len(self.plan.steps):
            return None
        return self.plan.steps[self.step_index]

    @property
    def next_step(self) -> Step | None:
        """The step after this one, if any."""
        if self.step_index is None or self.step_index + 1 >= len(self.plan.steps):
            return None
        return self.plan.steps[self.step_index + 1]

    @property
    def remaining_seconds(self) -> float | None:
        """Seconds left in the current step."""
        if self.status == STATUS_PAUSED:
            return self._paused_remaining
        if self.step_ends_at is None:
            return None
        return max(0.0, (self.step_ends_at - dt_util.utcnow()).total_seconds())

    @property
    def finish_at(self) -> datetime | None:
        """Estimated time the whole cook (rest included) is finished."""
        if self.status not in (STATUS_COOKING, STATUS_RESTING) or self.step_ends_at is None:
            return None
        assert self.step_index is not None
        later = sum(s.duration for s in self.plan.steps[self.step_index + 1 :])
        return self.step_ends_at + timedelta(seconds=later)

    def temp(self, celsius: float | None) -> str | None:
        """Format a temperature in the user's unit."""
        return None if celsius is None else fmt_temp(celsius, self.fahrenheit)

    # ------------------------------------------------------------------ #
    # Listeners
    # ------------------------------------------------------------------ #
    @callback
    def async_add_listener(self, update_callback: Callable[[], None]) -> CALLBACK_TYPE:
        """Listen for state changes."""
        self._listeners.append(update_callback)

        @callback
        def remove() -> None:
            self._listeners.remove(update_callback)

        return remove

    @callback
    def async_add_tick_listener(self, update_callback: Callable[[], None]) -> CALLBACK_TYPE:
        """Listen for the once-a-second countdown tick."""
        self._tick_listeners.append(update_callback)

        @callback
        def remove() -> None:
            self._tick_listeners.remove(update_callback)

        return remove

    @callback
    def _async_update(self) -> None:
        for update_callback in list(self._listeners):
            update_callback()
        self._store.async_delay_save(self._data_to_store, 1)

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    async def async_load(self) -> None:
        """Restore settings and any cook in progress."""
        data = await self._store.async_load() or {}
        for key, value in (data.get("settings") or {}).items():
            if key in DEFAULT_SETTINGS:
                try:
                    self.settings[key] = validate_setting(key, value)
                except HomeAssistantError:
                    _LOGGER.debug("Ignoring stored %s=%r", key, value)
        self.plan = self._build_plan()
        if run := data.get("run"):
            self._restore_run(run)
        self._start_probe_tracking()

    async def async_unload(self) -> None:
        """Stop timers and save state immediately."""
        self._cancel_step_timer()
        self._stop_tick()
        if self._unsub_probe:
            self._unsub_probe()
            self._unsub_probe = None
        await self._store.async_save(self._data_to_store())

    async def async_remove(self) -> None:
        """Delete stored state."""
        await self._store.async_remove()

    @callback
    def _data_to_store(self) -> dict[str, Any]:
        run = None
        if self.status != STATUS_READY:
            run = {
                "status": self.status,
                "step_index": self.step_index,
                "step_ends_at": self.step_ends_at.isoformat() if self.step_ends_at else None,
                "started_at": self.started_at.isoformat() if self.started_at else None,
                "waiting_for_probe": self.waiting_for_probe,
                "paused_from": self._paused_from,
                "paused_remaining": self._paused_remaining,
            }
        return {"settings": dict(self.settings), "run": run}

    @callback
    def _restore_run(self, run: dict[str, Any]) -> None:
        """Resume a cook after a restart, skipping silently past steps that ended meanwhile."""
        status = run.get("status")
        if status == STATUS_DONE:
            self.status = STATUS_DONE
            return
        steps = self.plan.steps
        index = run.get("step_index")
        if status not in RUNNING_STATUSES or not isinstance(index, int) or not 0 <= index < len(steps):
            return
        self.started_at = _parse_dt(run.get("started_at"))
        self.step_index = index
        self.waiting_for_probe = bool(run.get("waiting_for_probe"))

        if status == STATUS_PAUSED:
            self.status = STATUS_PAUSED
            self._paused_from = run.get("paused_from") or STATUS_COOKING
            self._paused_remaining = run.get("paused_remaining")
            return
        if self.waiting_for_probe:
            self.status = status
            self._start_tick()
            return

        ends = _parse_dt(run.get("step_ends_at"))
        if ends is None:
            self._reset()
            return
        now = dt_util.utcnow()
        while ends <= now:
            index += 1
            if index >= len(steps):
                self._reset()
                self.status = STATUS_DONE
                return
            ends += timedelta(seconds=steps[index].duration)
        if index != self.step_index:
            _LOGGER.info("%s: resumed after a restart at step %s", self.name, steps[index].title)
        self.step_index = index
        self.status = STATUS_RESTING if steps[index].phase == PHASE_REST else STATUS_COOKING
        self.step_ends_at = ends
        self._schedule_step_end()
        self._start_tick()

    # ------------------------------------------------------------------ #
    # Settings
    # ------------------------------------------------------------------ #
    def _build_plan(self, settings: dict[str, Any] | None = None) -> Plan:
        s = settings or self.settings
        return build_plan(
            cut=s[CONF_CUT],
            doneness=s[CONF_DONENESS],
            method=s[CONF_METHOD],
            thickness_mm=s[CONF_THICKNESS],
            flip_style=s[CONF_FLIP_STYLE],
            fahrenheit=self.fahrenheit,
        )

    @callback
    def set_setting(self, key: str, value: Any) -> None:
        """Change a cook setting (cut, doneness, method, thickness, flip style)."""
        if self.is_running:
            raise ServiceValidationError(
                "Settings are locked while a cook is in progress. Press Stop first."
            )
        self.settings[key] = validate_setting(key, value)
        self.plan = self._build_plan()
        if self.status == STATUS_DONE:
            self.status = STATUS_READY
        self._async_update()

    # ------------------------------------------------------------------ #
    # Controls
    # ------------------------------------------------------------------ #
    async def async_start(self, overrides: dict[str, Any] | None = None) -> None:
        """Start a cook, optionally changing settings first."""
        if self.is_running:
            raise ServiceValidationError("Already cooking. Press Stop to start over.")
        cleaned = {
            key: validate_setting(key, value)
            for key, value in (overrides or {}).items()
            if value is not None
        }
        self.settings.update(cleaned)
        self._reset()
        self.plan = self._build_plan()
        self.started_at = dt_util.utcnow()
        self._enter_step(0)

    async def async_next_step(self) -> None:
        """Skip to the next step now."""
        if not self.is_running or self.step_index is None:
            raise ServiceValidationError("No cook in progress. Press Start first.")
        self._paused_from = None
        self._paused_remaining = None
        self._enter_step(self.step_index + 1)

    async def async_pause_resume(self) -> None:
        """Pause or resume the current step."""
        if self.status == STATUS_PAUSED:
            self.status = self._paused_from or STATUS_COOKING
            remaining = self._paused_remaining
            self._paused_from = None
            self._paused_remaining = None
            if not self.waiting_for_probe:
                self.step_ends_at = dt_util.utcnow() + timedelta(seconds=remaining or 0)
                self._schedule_step_end()
            self._start_tick()
            self._async_update()
            if self.waiting_for_probe:
                self._check_probe()
            return
        if self.status not in (STATUS_COOKING, STATUS_RESTING):
            raise ServiceValidationError("No cook in progress to pause.")
        self._paused_from = self.status
        self._paused_remaining = self.remaining_seconds
        self._cancel_step_timer()
        self._stop_tick()
        self.step_ends_at = None
        self.status = STATUS_PAUSED
        self._async_update()

    async def async_stop(self) -> None:
        """Stop and reset."""
        was_active = self.status != STATUS_READY
        self._reset()
        self.plan = self._build_plan()
        self._async_update()
        if was_active:
            self.hass.bus.async_fire(EVENT_STOPPED, self._event_data("Steak timer stopped."))

    # ------------------------------------------------------------------ #
    # Step machinery
    # ------------------------------------------------------------------ #
    @callback
    def _reset(self) -> None:
        self._cancel_step_timer()
        self._stop_tick()
        self.status = STATUS_READY
        self.step_index = None
        self.step_ends_at = None
        self.started_at = None
        self.waiting_for_probe = False
        self._paused_from = None
        self._paused_remaining = None

    @callback
    def _enter_step(self, index: int, prefix: str = "") -> None:
        self._cancel_step_timer()
        if index >= len(self.plan.steps):
            self._finish()
            return
        step = self.plan.steps[index]
        self.step_index = index
        self.waiting_for_probe = False
        self.status = STATUS_RESTING if step.phase == PHASE_REST else STATUS_COOKING
        self.step_ends_at = dt_util.utcnow() + timedelta(seconds=step.duration)
        self._schedule_step_end()
        self._start_tick()
        self._async_update()
        self._announce(EVENT_STEP, f"{prefix}{step.alert}")
        self._check_probe()

    @callback
    def _finish(self) -> None:
        self._reset()
        self.status = STATUS_DONE
        self._async_update()
        self._announce(EVENT_FINISHED, "Time to eat! Slice across the grain and enjoy. 🍽️")

    @callback
    def _schedule_step_end(self) -> None:
        self._cancel_step_timer()
        if self.step_ends_at is not None:
            self._unsub_step = async_track_point_in_utc_time(
                self.hass, self._on_step_end, self.step_ends_at
            )

    @callback
    def _cancel_step_timer(self) -> None:
        if self._unsub_step:
            self._unsub_step()
            self._unsub_step = None

    @callback
    def _on_step_end(self, _now: datetime) -> None:
        self._unsub_step = None
        step = self.current_step
        if step is None or self.status not in (STATUS_COOKING, STATUS_RESTING):
            return
        if (
            step.probe_target_c is not None
            and self.probe_entity
            and self.probe_c is not None
            and self.probe_c < step.probe_target_c
        ):
            # The clock says done but the probe disagrees: wait for the probe.
            self.waiting_for_probe = True
            self.step_ends_at = None
            self._async_update()
            self._announce(
                EVENT_PROBE_WAIT,
                f"Time's up, but the probe reads {self.temp(self.probe_c)}. "
                f"I'll tell you when it hits {self.temp(step.probe_target_c)}.",
            )
            return
        assert self.step_index is not None
        self._enter_step(self.step_index + 1)

    # ------------------------------------------------------------------ #
    # Countdown tick
    # ------------------------------------------------------------------ #
    @callback
    def _start_tick(self) -> None:
        if self._unsub_tick is None:
            self._unsub_tick = async_track_time_interval(
                self.hass, self._on_tick, timedelta(seconds=1)
            )

    @callback
    def _stop_tick(self) -> None:
        if self._unsub_tick:
            self._unsub_tick()
            self._unsub_tick = None

    @callback
    def _on_tick(self, _now: datetime) -> None:
        for update_callback in list(self._tick_listeners):
            update_callback()

    # ------------------------------------------------------------------ #
    # Meat probe
    # ------------------------------------------------------------------ #
    @callback
    def _start_probe_tracking(self) -> None:
        if not (entity_id := self.probe_entity):
            return
        self._read_probe(self.hass.states.get(entity_id))
        self._unsub_probe = async_track_state_change_event(
            self.hass, [entity_id], self._on_probe_event
        )
        if self.is_running:
            self._check_probe()

    @callback
    def _read_probe(self, state: State | None) -> None:
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            self.probe_c = None
            return
        try:
            value = float(state.state)
            unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) or UnitOfTemperature.CELSIUS
            if unit != UnitOfTemperature.CELSIUS:
                value = TemperatureConverter.convert(value, unit, UnitOfTemperature.CELSIUS)
        except (ValueError, HomeAssistantError):
            self.probe_c = None
            return
        self.probe_c = value

    @callback
    def _on_probe_event(self, event: Event[EventStateChangedData]) -> None:
        self._read_probe(event.data["new_state"])
        if self.is_running:
            self._async_update()
            self._check_probe()

    @callback
    def _check_probe(self) -> None:
        """Move on as soon as the probe reaches this step's target."""
        if self.status != STATUS_COOKING or self.probe_c is None:
            return
        step = self.current_step
        if step is None or self.step_index is None:
            return
        prefix = f"Probe reads {self.temp(self.probe_c)}. "
        done_c = self.plan.probe_done_c
        if done_c is not None and self.probe_c >= done_c:
            # Pan/grill: it's done whatever step we're on, so skip straight to the rest.
            rest_index = next(
                (i for i, s in enumerate(self.plan.steps) if s.phase == PHASE_REST),
                len(self.plan.steps),
            )
            self._enter_step(max(rest_index, self.step_index + 1), prefix=prefix)
            return
        if step.probe_target_c is not None and self.probe_c >= step.probe_target_c:
            self._enter_step(self.step_index + 1, prefix=prefix)

    # ------------------------------------------------------------------ #
    # Events and notifications
    # ------------------------------------------------------------------ #
    @callback
    def _event_data(self, message: str) -> dict[str, Any]:
        step = self.current_step
        return {
            "entry_id": self.entry.entry_id,
            "name": self.name,
            "status": self.status,
            "message": message,
            "step": step.key if step else None,
            "title": step.title if step else None,
            "instruction": step.instruction if step else None,
            "step_number": self.step_index + 1 if self.step_index is not None else None,
            "total_steps": len(self.plan.steps),
            "duration": step.duration if step else None,
            "ends_at": self.step_ends_at.isoformat() if self.step_ends_at else None,
            "probe_temperature": self.temp(self.probe_c),
        }

    @callback
    def _announce(self, event_type: str, message: str) -> None:
        self.hass.bus.async_fire(event_type, self._event_data(message))
        if self.notify_service:
            self.hass.async_create_task(self._async_notify(message))

    async def _async_notify(self, message: str) -> None:
        service = self.notify_service or ""
        domain, _, name = service.partition(".")
        if not name:
            domain, name = "notify", domain
        data: dict[str, Any] = {"title": f"🥩 {self.name}", "message": message}
        if name.startswith("mobile_app_"):
            data["data"] = {
                "tag": f"steak_timer_{self.entry.entry_id}",  # replaces the previous one
                "channel": "Steak Timer",  # Android: its own sound/importance settings
                "importance": "high",
                "priority": "high",
                "ttl": 0,
                "push": {"interruption-level": "time-sensitive"},  # iOS
            }
        try:
            await self.hass.services.async_call(domain, name, data, blocking=True)
        except Exception as err:  # noqa: BLE001 - a bad notify target must never break the timer
            _LOGGER.warning("%s: couldn't send notification via %s: %s", self.name, service, err)
