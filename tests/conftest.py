"""Fixtures for Karlsruhe Sensor City tests."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from custom_components.karlsruhe_sensorcity.const import SERVICE_URL
from homeassistant.util import dt as dt_util

pytest_plugins = ["pytest_homeassistant_custom_component"]

WIND_ID = "d242d601-a7b8-4965-88fc-a799b03097a5"
TEMP_ID = "ea78f1e5-4b4f-448c-a2c2-5c7f678d73ff"
TEMP155_ID = "02770a9f-25d9-4edf-ab03-c77187b83fae"
SOIL_ID = "572a2a14-c4db-47c6-9be9-cfabc6cb5509"
STATION_154 = "154 - Zündhütle - Südtangente"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integrations in all tests."""
    yield


def _now_ms(minutes_ago: float = 3) -> int:
    return int((dt_util.utcnow() - timedelta(minutes=minutes_ago)).timestamp() * 1000)


def feature(attributes: dict[str, Any], x: float | None = None, y: float | None = None):
    result: dict[str, Any] = {"attributes": attributes}
    if x is not None:
        result["geometry"] = {"x": x, "y": y}
    return result


def device_list() -> dict[str, Any]:
    """Response of layer 1 (device list)."""
    return {
        "features": [
            feature(
                {
                    "device_id": WIND_ID,
                    "name": STATION_154,
                    "beschreibung": "Wind-Sensor",
                    "stadtteil": "Durlach",
                },
                8.45,
                48.99,
            ),
            feature(
                {
                    "device_id": TEMP_ID,
                    "name": STATION_154,
                    "beschreibung": "Temperatur-Sensor",
                    "stadtteil": "Durlach",
                },
                8.45,
                48.99,
            ),
            feature(
                {
                    "device_id": TEMP155_ID,
                    "name": "155 - Steinkreuzstraße",
                    "beschreibung": "Temperatur-Sensor",
                    "stadtteil": "Durlach",
                },
                8.455,
                48.975,
            ),
            feature(
                {
                    "device_id": SOIL_ID,
                    "name": "064 - Rintheimer Hauptstraße",
                    "beschreibung": "Boden-Sensor",
                    "stadtteil": "Rintheim",
                },
                8.44,
                49.01,
            ),
            # Unknown type is ignored
            feature(
                {"device_id": "x1", "name": "999 - Test", "beschreibung": "Sonstiges"}
            ),
        ]
    }


def wind_record(minutes_ago: float = 3) -> dict[str, Any]:
    return {
        "features": [
            feature(
                {
                    "device_id": WIND_ID,
                    "name": "154 - Zuendhuetle - Suedtangente",
                    "measured_at": _now_ms(minutes_ago),
                    "wind_average_kmh": 6.048,
                    "wind_direction_degree": 34,
                    "windgust_1s_kmh": 10.368,
                    "windgust_3s_kmh": 9.684,
                    "deg_1s_gust": 19,
                }
            )
        ]
    }


def temp_record(device_id: str = TEMP_ID, minutes_ago: float = 3) -> dict[str, Any]:
    return {
        "features": [
            feature(
                {
                    "device_id": device_id,
                    "measured_at": _now_ms(minutes_ago),
                    "temp": 4.6,
                    "press": 102150,
                    "luftfeuchte": 92.4,
                    "sonnenstrahlung": 0,
                    "batteriestatus": 4.2,
                }
            )
        ]
    }


def soil_record() -> dict[str, Any]:
    return {
        "features": [
            feature(
                {
                    "device_id": SOIL_ID,
                    "measured_at": _now_ms(),
                    "soil_moisture_at_depth_01": 60.09,
                    "soil_moisture_at_depth_61": -5,
                    "soil_temperature_at_depth_01": 7.18,
                    "soil_temperature_at_depth_61": -327.68,
                    "battery_voltage": "3.039",
                    "baumart": "Fraxinus americana",
                    "einbaudatum": 1779919200000,
                }
            )
        ]
    }


def layer_url(layer: int) -> str:
    return f"{SERVICE_URL}/{layer}/query"
