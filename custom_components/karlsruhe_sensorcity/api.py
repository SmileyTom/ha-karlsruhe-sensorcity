"""Client for the Karlsruhe Sensor City ArcGIS FeatureServer."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime
import math
import re
from typing import Any

import aiohttp

from homeassistant.util import slugify

from .const import (
    BESCHREIBUNG,
    DATA_LAYER,
    LAYER_DEVICES,
    REQUEST_TIMEOUT,
    SENSOR_TYPE_SOIL,
    SERVICE_URL,
)

_TYPE_BY_BESCHREIBUNG = {value: key for key, value in BESCHREIBUNG.items()}
_SAFE_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")
_EARTH_RADIUS_KM = 6371.0
# Be gentle with the city's server
_MAX_PARALLEL_REQUESTS = 4


class SensorCityError(Exception):
    """Generic error talking to the Geoportal."""


class SensorCityConnectionError(SensorCityError):
    """The Geoportal could not be reached."""


@dataclass(frozen=True, slots=True)
class SensorDevice:
    """One physical sensor as listed in the Geoportal."""

    device_id: str
    sensor_type: str
    name: str
    district: str | None
    latitude: float | None
    longitude: float | None


@dataclass(slots=True)
class Station:
    """A location that hosts one or more sensors (grouped by name)."""

    key: str
    name: str
    district: str | None
    latitude: float | None
    longitude: float | None
    devices: dict[str, SensorDevice] = field(default_factory=dict)

    @property
    def sensor_types(self) -> list[str]:
        """Sensor types available at this station, in canonical order."""
        return [t for t in BESCHREIBUNG if t in self.devices]

    def distance_km(self, latitude: float, longitude: float) -> float | None:
        """Great-circle distance to the given point."""
        if self.latitude is None or self.longitude is None:
            return None
        lat1, lon1, lat2, lon2 = map(
            math.radians, (latitude, longitude, self.latitude, self.longitude)
        )
        hav = (
            math.sin((lat2 - lat1) / 2) ** 2
            + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
        )
        return 2 * _EARTH_RADIUS_KM * math.asin(math.sqrt(hav))


def station_key(name: str) -> str:
    """Stable key for a station derived from its name."""
    return slugify(name) or "station"


def sql_string(value: str) -> str:
    """Quote a value as an SQL string literal for an ArcGIS where clause."""
    return "'" + value.replace("'", "''") + "'"


def parse_timestamp(value: Any) -> datetime | None:
    """Convert an ArcGIS epoch-milliseconds value to an aware datetime."""
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(float(value) / 1000, tz=UTC)
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def has_layered_soil_values(record: dict[str, Any] | None) -> bool:
    """True if a soil record carries per-depth values."""
    return bool(record) and any(
        value is not None
        for key, value in record.items()
        if key.startswith(("soil_moisture_at_depth_", "soil_temperature_at_depth_"))
    )


def group_stations(devices: list[SensorDevice]) -> dict[str, Station]:
    """Group devices that share a name into stations."""
    stations: dict[str, Station] = {}
    for device in devices:
        key = station_key(device.name)
        station = stations.get(key)
        if station is None:
            station = stations[key] = Station(
                key=key,
                name=device.name,
                district=device.district,
                latitude=device.latitude,
                longitude=device.longitude,
            )
        station.devices.setdefault(device.sensor_type, device)
        if station.latitude is None and device.latitude is not None:
            station.latitude, station.longitude = device.latitude, device.longitude
        if not station.district and device.district:
            station.district = device.district
    return stations


class SensorCityClient:
    """Read-only access to the Sensor City FeatureServer."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        self._session = session

    async def _query(self, layer: int, params: dict[str, str]) -> list[dict[str, Any]]:
        """Run a query against a layer and return the features."""
        url = f"{SERVICE_URL}/{layer}/query"
        query = {"f": "json", **params}
        try:
            async with self._session.get(
                url, params=query, timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
            ) as resp:
                resp.raise_for_status()
                payload = await resp.json(content_type=None)
        except (TimeoutError, aiohttp.ClientError) as err:
            raise SensorCityConnectionError(str(err) or type(err).__name__) from err
        except ValueError as err:
            raise SensorCityError(f"Ungültige Antwort: {err}") from err

        if not isinstance(payload, dict):
            raise SensorCityError("Unerwartetes Antwortformat")
        if "error" in payload:
            error = payload["error"] or {}
            raise SensorCityError(
                f"ArcGIS-Fehler {error.get('code')}: {error.get('message')}"
            )
        features = payload.get("features")
        if not isinstance(features, list):
            raise SensorCityError("Antwort enthält keine Features")
        return features

    async def async_get_devices(self) -> list[SensorDevice]:
        """List all known sensors with their type and location."""
        features = await self._query(
            LAYER_DEVICES,
            {
                "where": "1=1",
                "outFields": "device_id,name,beschreibung,stadtteil",
                "returnGeometry": "true",
                "outSR": "4326",
            },
        )
        devices: list[SensorDevice] = []
        for feature in features:
            attrs = feature.get("attributes") or {}
            sensor_type = _TYPE_BY_BESCHREIBUNG.get(attrs.get("beschreibung") or "")
            device_id = attrs.get("device_id")
            name = (attrs.get("name") or "").strip()
            if not sensor_type or not device_id or not name:
                continue
            geometry = feature.get("geometry") or {}
            lon, lat = geometry.get("x"), geometry.get("y")
            devices.append(
                SensorDevice(
                    device_id=str(device_id),
                    sensor_type=sensor_type,
                    name=name,
                    district=(attrs.get("stadtteil") or "").strip() or None,
                    latitude=float(lat) if isinstance(lat, (int, float)) else None,
                    longitude=float(lon) if isinstance(lon, (int, float)) else None,
                )
            )
        return devices

    async def async_get_stations(self) -> dict[str, Station]:
        """All stations keyed by station key."""
        return group_stations(await self.async_get_devices())

    async def async_find_device_id(self, sensor_type: str, name: str) -> str | None:
        """Look up a device id by exact station name and type (migration helper)."""
        features = await self._query(
            LAYER_DEVICES,
            {
                "where": (
                    f"beschreibung = {sql_string(BESCHREIBUNG[sensor_type])} "
                    f"AND name = {sql_string(name)}"
                ),
                "outFields": "device_id",
                "orderByFields": "measured_at DESC",
                "resultRecordCount": "1",
                "returnGeometry": "false",
            },
        )
        if not features:
            return None
        device_id = (features[0].get("attributes") or {}).get("device_id")
        return str(device_id) if device_id else None

    async def async_get_latest(
        self, sensor_type: str, device_id: str
    ) -> dict[str, Any] | None:
        """Newest measurement of one device, or None if there is none."""
        if not _SAFE_ID.match(device_id):
            raise SensorCityError(f"Ungültige Geräte-ID: {device_id!r}")
        record = await self._latest_from_layer(DATA_LAYER[sensor_type], device_id)
        if sensor_type == SENSOR_TYPE_SOIL and not has_layered_soil_values(record):
            # Some soil sensors (SenseCap) only report a single moisture and
            # temperature value, which only exists in the device layer.
            current = await self._latest_from_layer(LAYER_DEVICES, device_id)
            if current is not None:
                return current
        return record

    async def _latest_from_layer(
        self, layer: int, device_id: str
    ) -> dict[str, Any] | None:
        features = await self._query(
            layer,
            {
                "where": f"device_id = {sql_string(device_id)}",
                "outFields": "*",
                "orderByFields": "measured_at DESC",
                "resultRecordCount": "1",
                "returnGeometry": "false",
            },
        )
        if not features:
            return None
        return dict(features[0].get("attributes") or {})

    async def async_get_latest_many(
        self, devices: list[tuple[str, str]]
    ) -> dict[str, dict[str, Any] | BaseException | None]:
        """Fetch the newest measurement for several (sensor_type, device_id) pairs."""
        semaphore = asyncio.Semaphore(_MAX_PARALLEL_REQUESTS)

        async def _fetch(sensor_type: str, device_id: str) -> dict[str, Any] | None:
            async with semaphore:
                return await self.async_get_latest(sensor_type, device_id)

        results = await asyncio.gather(
            *(_fetch(t, d) for t, d in devices),
            return_exceptions=True,
        )
        return {
            device_id: result
            for (_, device_id), result in zip(devices, results, strict=True)
        }
