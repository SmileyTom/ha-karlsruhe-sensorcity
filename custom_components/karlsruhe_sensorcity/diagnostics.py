"""Diagnostics for Karlsruhe Sensor City."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import SensorCityConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SensorCityConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry (all data is public open data)."""
    coordinator = entry.runtime_data
    return {
        "entry": {
            "title": entry.title,
            "version": f"{entry.version}.{entry.minor_version}",
            "data": dict(entry.data),
            "options": dict(entry.options),
        },
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            "last_exception": repr(coordinator.last_exception)
            if coordinator.last_exception
            else None,
            "update_interval": str(coordinator.update_interval),
            "max_age": str(coordinator.max_age),
        },
        "data": coordinator.data,
    }
