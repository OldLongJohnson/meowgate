"""Diagnostics support for Meowgate."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .hub import MeowgateHub

TO_REDACT = {"door_sensor"}

async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, config_entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    hub: MeowgateHub = hass.data[DOMAIN][config_entry.entry_id]

    diagnostics_data = {
        "config_entry": async_redact_data(config_entry.as_dict(), TO_REDACT),
        "cats_data": hub._data,
        "events": hub._events,
        "debug_logs": hub.get_debug_logs() if hasattr(hub, "get_debug_logs") else [],
        "debug_mode_enabled": config_entry.data.get("debug_mode", False),
    }

    return diagnostics_data
