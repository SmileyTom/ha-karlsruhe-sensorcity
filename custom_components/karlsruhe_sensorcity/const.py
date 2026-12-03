"""Constants for Karlsruhe Sensor City."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "karlsruhe_sensorcity"

SERVICE_URL: Final = (
    "https://geoportal.karlsruhe.de/ags04/rest/services/Hosted/"
    "Sensordaten_NodeRED/FeatureServer"
)
DASHBOARD_URL: Final = "https://geoportal.karlsruhe.de/sensorcity/Dashboard/"

ATTRIBUTION: Final = (
    "Datenquelle: Stadt Karlsruhe – Sensor City, "
    "Datenlizenz Deutschland – Namensnennung – Version 2.0"
)

# Sensor types (stored in the config entry)
SENSOR_TYPE_WIND: Final = "wind"
SENSOR_TYPE_TEMPERATURE: Final = "temperature"
SENSOR_TYPE_SOIL: Final = "soil"
SENSOR_TYPE_RAIN: Final = "rain"
SENSOR_TYPE_WATER_LEVEL: Final = "water_level"

SENSOR_TYPES: Final = (
    SENSOR_TYPE_WIND,
    SENSOR_TYPE_TEMPERATURE,
    SENSOR_TYPE_SOIL,
    SENSOR_TYPE_RAIN,
    SENSOR_TYPE_WATER_LEVEL,
)

# Value of the "beschreibung" field in the Geoportal for each type
BESCHREIBUNG: Final = {
    SENSOR_TYPE_WIND: "Wind-Sensor",
    SENSOR_TYPE_TEMPERATURE: "Temperatur-Sensor",
    SENSOR_TYPE_SOIL: "Boden-Sensor",
    SENSOR_TYPE_RAIN: "Regenschreiber",
    SENSOR_TYPE_WATER_LEVEL: "Wasserpegel-Sensor",
}

# Layer 1 holds one record per device but is only updated sporadically.
# Current measurements are read from the archive layers (new value every ~10 min).
LAYER_DEVICES: Final = 1
DATA_LAYER: Final = {
    SENSOR_TYPE_TEMPERATURE: 2,
    SENSOR_TYPE_RAIN: 3,
    SENSOR_TYPE_SOIL: 4,
    SENSOR_TYPE_WIND: 5,
    # Water levels have no archive layer; layer 1 is kept current for them.
    SENSOR_TYPE_WATER_LEVEL: LAYER_DEVICES,
}

# Config entry keys
CONF_STATION_KEY: Final = "station_key"
CONF_STATION_NAME: Final = "station_name"
CONF_DEVICES: Final = "devices"
CONF_DEVICE_ID: Final = "device_id"
CONF_SENSOR_TYPE: Final = "sensor_type"
CONF_SENSOR_TYPES: Final = "sensor_types"

# Options
CONF_SCAN_INTERVAL: Final = "scan_interval"  # minutes
CONF_MAX_AGE: Final = "max_age"  # hours
DEFAULT_SCAN_INTERVAL: Final = 10
DEFAULT_MAX_AGE: Final = 2

REQUEST_TIMEOUT: Final = 30
