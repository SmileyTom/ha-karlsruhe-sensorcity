"""Karlsruhe Sensor City integration."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SensorCityClient, SensorCityError, station_key
from .const import (
    CONF_DEVICE_ID,
    CONF_DEVICES,
    CONF_SENSOR_TYPE,
    CONF_STATION_KEY,
    CONF_STATION_NAME,
    DOMAIN,
    SENSOR_TYPES,
)
from .coordinator import SensorCityConfigEntry, SensorCityCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: SensorCityConfigEntry) -> bool:
    """Set up a Sensor City station from a config entry."""
    client = SensorCityClient(async_get_clientsession(hass))

    await _async_resolve_device_ids(hass, entry, client)

    coordinator = SensorCityCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SensorCityConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_resolve_device_ids(
    hass: HomeAssistant, entry: SensorCityConfigEntry, client: SensorCityClient
) -> None:
    """Fill in device ids for entries migrated from version 1.

    Version 1 identified a sensor by its name; the archive layers that carry the
    current data are queried by device id, so look it up once and store it.
    """
    devices: list[dict[str, Any]] = entry.data[CONF_DEVICES]
    if all(device.get(CONF_DEVICE_ID) for device in devices):
        return

    resolved: list[dict[str, Any]] = []
    for device in devices:
        if device.get(CONF_DEVICE_ID):
            resolved.append(device)
            continue
        try:
            device_id = await client.async_find_device_id(
                device[CONF_SENSOR_TYPE], entry.data[CONF_STATION_NAME]
            )
        except SensorCityError as err:
            raise ConfigEntryNotReady(
                f"Geräte-ID für {entry.title} konnte nicht ermittelt werden: {err}"
            ) from err
        if device_id is None:
            raise ConfigEntryError(
                f"Sensor '{entry.data[CONF_STATION_NAME]}' ist im Geoportal nicht "
                "mehr vorhanden. Bitte die Integration neu einrichten."
            )
        resolved.append(
            {CONF_SENSOR_TYPE: device[CONF_SENSOR_TYPE], CONF_DEVICE_ID: device_id}
        )

    hass.config_entries.async_update_entry(
        entry, data={**entry.data, CONF_DEVICES: resolved}
    )


async def async_migrate_entry(
    hass: HomeAssistant, entry: SensorCityConfigEntry
) -> bool:
    """Migrate old config entries."""
    if entry.version > 2:
        # Downgrade from a future version is not supported
        return False

    if entry.version == 1:
        sensor_type = entry.data.get("sensor_type")
        if sensor_type not in SENSOR_TYPES:
            _LOGGER.error(
                "Unbekannter Sensor-Typ in Eintrag %s: %s", entry.title, sensor_type
            )
            return False
        station_name = entry.data.get("station_name") or entry.title
        key = station_key(station_name)

        new_data = {
            CONF_STATION_KEY: key,
            CONF_STATION_NAME: station_name,
            # The device id is looked up on the next setup (needs network access)
            CONF_DEVICES: [{CONF_SENSOR_TYPE: sensor_type, CONF_DEVICE_ID: None}],
        }

        # One entry per station from now on. If another entry of the same
        # station already took the new unique id, keep the old one.
        taken = {
            other.unique_id
            for other in hass.config_entries.async_entries(DOMAIN)
            if other.entry_id != entry.entry_id
        }
        unique_id = key if key not in taken else entry.unique_id

        hass.config_entries.async_update_entry(
            entry, data=new_data, unique_id=unique_id, version=2, minor_version=1
        )
        _LOGGER.info("Eintrag %s auf Version 2 migriert", entry.title)

    return True
