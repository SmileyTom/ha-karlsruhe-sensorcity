"""Config flow for Karlsruhe Sensor City."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api import SensorCityClient, SensorCityError, Station
from .const import (
    CONF_DEVICE_ID,
    CONF_DEVICES,
    CONF_MAX_AGE,
    CONF_SCAN_INTERVAL,
    CONF_SENSOR_TYPE,
    CONF_SENSOR_TYPES,
    CONF_STATION_KEY,
    CONF_STATION_NAME,
    DEFAULT_MAX_AGE,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    SENSOR_TYPES,
)
from .coordinator import SensorCityConfigEntry

_LOGGER = logging.getLogger(__name__)

CONF_STATION = "station"

# Short type names used inside the station labels (the selector itself
# cannot translate dynamic option labels).
_TYPE_LABELS = {
    "de": {
        "wind": "Wind",
        "temperature": "Temperatur",
        "soil": "Boden",
        "rain": "Regen",
        "water_level": "Pegel",
    },
    "en": {
        "wind": "wind",
        "temperature": "temperature",
        "soil": "soil",
        "rain": "rain",
        "water_level": "water level",
    },
}


class KarlsruheSensorCityConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Karlsruhe Sensor City."""

    VERSION = 2
    MINOR_VERSION = 1

    def __init__(self) -> None:
        self._stations: dict[str, Station] = {}
        self._sensor_type: str | None = None

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: SensorCityConfigEntry,
    ) -> OptionsFlowHandler:
        """Options: polling interval and maximum data age."""
        return OptionsFlowHandler()

    # ---------------------------------------------------------------- helpers

    async def _async_load_stations(self) -> None:
        client = SensorCityClient(async_get_clientsession(self.hass))
        self._stations = await client.async_get_stations()

    def _configured_devices(
        self, exclude_entry_id: str | None = None
    ) -> tuple[set[str], set[tuple[str, str]]]:
        """Device ids (and legacy station/type pairs) already in use."""
        device_ids: set[str] = set()
        legacy: set[tuple[str, str]] = set()
        for entry in self._async_current_entries(include_ignore=False):
            if entry.entry_id == exclude_entry_id or entry.version < 2:
                continue
            for device in entry.data.get(CONF_DEVICES, []):
                if device.get(CONF_DEVICE_ID):
                    device_ids.add(device[CONF_DEVICE_ID])
                else:
                    legacy.add((entry.data[CONF_STATION_KEY], device[CONF_SENSOR_TYPE]))
        return device_ids, legacy

    def _free_types(
        self, station: Station, exclude_entry_id: str | None = None
    ) -> list[str]:
        """Sensor types of a station that no other entry uses yet."""
        device_ids, legacy = self._configured_devices(exclude_entry_id)
        return [
            sensor_type
            for sensor_type, device in station.devices.items()
            if device.device_id not in device_ids
            and (station.key, sensor_type) not in legacy
        ]

    def _type_label(self, sensor_type: str) -> str:
        language = "de" if self.hass.config.language.startswith("de") else "en"
        return _TYPE_LABELS[language][sensor_type]

    def _station_label(self, station: Station, types: list[str]) -> str:
        parts = [station.name]
        if station.district:
            parts[0] += f" ({station.district})"
        parts.append(", ".join(self._type_label(t) for t in SENSOR_TYPES if t in types))
        distance = station.distance_km(
            self.hass.config.latitude, self.hass.config.longitude
        )
        if distance is not None and distance < 100:
            parts.append(
                f"{distance:.1f} km".replace(
                    ".", "," if self.hass.config.language.startswith("de") else "."
                )
            )
        return " · ".join(parts)

    # ------------------------------------------------------------- user steps

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 1: choose the kind of sensor."""
        errors: dict[str, str] = {}

        if not self._stations:
            try:
                await self._async_load_stations()
            except SensorCityError as err:
                _LOGGER.warning("Stationsliste konnte nicht geladen werden: %s", err)
                errors["base"] = "cannot_connect"

        if user_input is not None and not errors:
            self._sensor_type = user_input[CONF_SENSOR_TYPE]
            return await self.async_step_station()

        available = {
            sensor_type: sum(
                1
                for station in self._stations.values()
                if sensor_type in self._free_types(station)
            )
            for sensor_type in SENSOR_TYPES
        }
        if self._stations and not any(available.values()):
            return self.async_abort(reason="no_stations_left")

        options = [t for t in SENSOR_TYPES if available.get(t)] or list(SENSOR_TYPES)
        schema = vol.Schema(
            {
                vol.Required(CONF_SENSOR_TYPE, default=options[0]): SelectSelector(
                    SelectSelectorConfig(
                        options=options,
                        translation_key=CONF_SENSOR_TYPE,
                        mode=SelectSelectorMode.LIST,
                    )
                )
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_station(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: pick the station from a list."""
        assert self._sensor_type is not None

        if user_input is not None:
            station = self._stations[user_input[CONF_STATION]]
            return await self._async_create_or_extend(station)

        choices = [
            (station, free)
            for station in self._stations.values()
            if self._sensor_type in (free := self._free_types(station))
        ]
        if not choices:
            return self.async_abort(reason="no_stations_left")
        choices.sort(key=lambda item: item[0].name.casefold())

        schema = vol.Schema(
            {
                vol.Required(CONF_STATION): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            SelectOptionDict(
                                value=station.key,
                                label=self._station_label(station, free),
                            )
                            for station, free in choices
                        ],
                        mode=SelectSelectorMode.DROPDOWN,
                        sort=False,
                    )
                )
            }
        )
        return self.async_show_form(
            step_id="station",
            data_schema=schema,
            description_placeholders={"count": str(len(choices))},
        )

    async def _async_create_or_extend(self, station: Station) -> ConfigFlowResult:
        """Create an entry for the station, or add new sensors to its entry."""
        free = self._free_types(station)
        devices = [
            {CONF_SENSOR_TYPE: t, CONF_DEVICE_ID: station.devices[t].device_id}
            for t in SENSOR_TYPES
            if t in free
        ]

        await self.async_set_unique_id(station.key)
        if (
            existing := self._async_current_entries_by_unique_id(station.key)
        ) is not None:
            if not devices:
                return self.async_abort(reason="already_configured")
            return self.async_update_reload_and_abort(
                existing,
                data_updates={CONF_DEVICES: [*existing.data[CONF_DEVICES], *devices]},
                reason="devices_added",
            )

        return self.async_create_entry(
            title=station.name,
            data={
                CONF_STATION_KEY: station.key,
                CONF_STATION_NAME: station.name,
                CONF_DEVICES: devices,
            },
        )

    def _async_current_entries_by_unique_id(
        self, unique_id: str
    ) -> SensorCityConfigEntry | None:
        for entry in self._async_current_entries(include_ignore=False):
            if entry.unique_id == unique_id:
                return entry
        return None

    # ------------------------------------------------------------ reconfigure

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose which sensors of the station are included."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if not self._stations:
            try:
                await self._async_load_stations()
            except SensorCityError as err:
                _LOGGER.warning("Stationsliste konnte nicht geladen werden: %s", err)
                errors["base"] = "cannot_connect"

        station = self._stations.get(entry.data[CONF_STATION_KEY])
        if self._stations and station is None:
            return self.async_abort(reason="station_not_found")

        current = [d[CONF_SENSOR_TYPE] for d in entry.data[CONF_DEVICES]]

        if user_input is not None and station is not None:
            selected = user_input[CONF_SENSOR_TYPES]
            if not selected:
                errors[CONF_SENSOR_TYPES] = "no_sensor_selected"
            else:
                known = {d[CONF_SENSOR_TYPE]: d for d in entry.data[CONF_DEVICES]}
                devices = [
                    known.get(t)
                    or {
                        CONF_SENSOR_TYPE: t,
                        CONF_DEVICE_ID: station.devices[t].device_id,
                    }
                    for t in SENSOR_TYPES
                    if t in selected
                ]
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_DEVICES: devices}
                )

        options = (
            [t for t in SENSOR_TYPES if t in self._free_types(station, entry.entry_id)]
            if station is not None
            else current
        )
        schema = vol.Schema(
            {
                vol.Required(CONF_SENSOR_TYPES, default=current): SelectSelector(
                    SelectSelectorConfig(
                        options=options,
                        translation_key=CONF_SENSOR_TYPE,
                        multiple=True,
                        mode=SelectSelectorMode.LIST,
                    )
                )
            }
        )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=schema,
            errors=errors,
            description_placeholders={"station": entry.title},
        )


class OptionsFlowHandler(OptionsFlowWithReload):
    """Polling interval and how old data may be."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                data={key: int(value) for key, value in user_input.items()}
            )

        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=5,
                        max=60,
                        step=1,
                        unit_of_measurement="min",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_MAX_AGE,
                    default=options.get(CONF_MAX_AGE, DEFAULT_MAX_AGE),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=1,
                        max=72,
                        step=1,
                        unit_of_measurement="h",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
