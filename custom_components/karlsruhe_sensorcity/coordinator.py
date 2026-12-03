"""DataUpdateCoordinator for Karlsruhe Sensor City."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SensorCityClient, SensorCityConnectionError
from .const import (
    CONF_DEVICE_ID,
    CONF_DEVICES,
    CONF_MAX_AGE,
    CONF_SCAN_INTERVAL,
    CONF_SENSOR_TYPE,
    DEFAULT_MAX_AGE,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)

try:  # Home Assistant 2026.12+
    from homeassistant.helpers.update_coordinator import UpdateFailedUnreachable
except ImportError:  # pragma: no cover - older Home Assistant
    UpdateFailedUnreachable = UpdateFailed  # type: ignore[misc,assignment]

_LOGGER = logging.getLogger(__name__)

type SensorCityConfigEntry = ConfigEntry[SensorCityCoordinator]


class SensorCityCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """Fetches the newest measurement of every device of one station."""

    config_entry: SensorCityConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: SensorCityConfigEntry,
        client: SensorCityClient,
    ) -> None:
        self.client = client
        self.devices: list[tuple[str, str]] = [
            (device[CONF_SENSOR_TYPE], device[CONF_DEVICE_ID])
            for device in entry.data[CONF_DEVICES]
        ]
        self.max_age = timedelta(hours=entry.options.get(CONF_MAX_AGE, DEFAULT_MAX_AGE))
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(
                minutes=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
        )

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        results = await self.client.async_get_latest_many(self.devices)

        data: dict[str, dict[str, Any]] = {}
        errors: list[BaseException] = []
        for device_id, result in results.items():
            if isinstance(result, BaseException):
                errors.append(result)
                _LOGGER.debug("Abruf für %s fehlgeschlagen: %s", device_id, result)
            elif result is not None:
                data[device_id] = result

        if errors and not data:
            first = errors[0]
            if all(isinstance(err, SensorCityConnectionError) for err in errors):
                raise UpdateFailedUnreachable(
                    f"Geoportal Karlsruhe nicht erreichbar: {first}"
                ) from first
            raise UpdateFailed(f"Fehler beim Abruf von Sensor City: {first}") from first
        if not data:
            raise UpdateFailed("Keine Messwerte für diese Station gefunden")
        return data
