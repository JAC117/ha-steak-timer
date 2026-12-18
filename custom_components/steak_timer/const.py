"""Constants for the Steak Timer integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "steak_timer"
DEFAULT_NAME: Final = "Steak Timer"

STORAGE_VERSION: Final = 1

# Options
CONF_NOTIFY_SERVICE: Final = "notify_service"
CONF_PROBE_ENTITY: Final = "probe_entity"

# Cook settings (stored per timer, changed with the select/number entities)
CONF_CUT: Final = "cut"
CONF_DONENESS: Final = "doneness"
CONF_METHOD: Final = "method"
CONF_THICKNESS: Final = "thickness"
CONF_FLIP_STYLE: Final = "flip_style"

DEFAULT_SETTINGS: Final = {
    CONF_CUT: "scotch_fillet",
    CONF_DONENESS: "medium_rare",
    CONF_METHOD: "pan_sear",
    CONF_THICKNESS: 30,
    CONF_FLIP_STYLE: "once",
}

# Status
STATUS_READY: Final = "ready"
STATUS_COOKING: Final = "cooking"
STATUS_PAUSED: Final = "paused"
STATUS_RESTING: Final = "resting"
STATUS_DONE: Final = "done"
STATUSES: Final = [STATUS_READY, STATUS_COOKING, STATUS_PAUSED, STATUS_RESTING, STATUS_DONE]
RUNNING_STATUSES: Final = (STATUS_COOKING, STATUS_RESTING, STATUS_PAUSED)

# Events fired on the Home Assistant bus (use them in automations)
EVENT_STEP: Final = "steak_timer_step"  # a new step started (flip, rest, ...)
EVENT_PROBE_WAIT: Final = "steak_timer_probe_wait"  # time's up but probe isn't at target
EVENT_FINISHED: Final = "steak_timer_finished"  # rest finished, time to eat
EVENT_STOPPED: Final = "steak_timer_stopped"  # stopped by the user

# Services
ATTR_CONFIG_ENTRY_ID: Final = "config_entry_id"
SERVICE_START: Final = "start"
SERVICE_NEXT_STEP: Final = "next_step"
SERVICE_PAUSE_RESUME: Final = "pause_resume"
SERVICE_STOP: Final = "stop"
