"""Sensor platform for Karlsruhe Sensor City."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    DEGREE,
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfIrradiance,
    UnitOfLength,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .api import has_layered_soil_values, parse_timestamp
from .const import (
    ATTRIBUTION,
    CONF_DEVICE_ID,
    CONF_DEVICES,
    CONF_SENSOR_TYPE,
    CONF_STATION_NAME,
    DASHBOARD_URL,
    DOMAIN,
    SENSOR_TYPE_RAIN,
    SENSOR_TYPE_SOIL,
    SENSOR_TYPE_TEMPERATURE,
    SENSOR_TYPE_WATER_LEVEL,
    SENSOR_TYPE_WIND,
)
from .coordinator import SensorCityConfigEntry, SensorCityCoordinator

PARALLEL_UPDATES = 0

# Compass points; the values are translation keys (shown as N, NNO, … in German)
COMPASS = [
    "n", "nno", "no", "ono", "o", "oso", "so", "sso",
    "s", "ssw", "sw", "wsw", "w", "wnw", "nw", "nnw",
]  # fmt: skip

# The sensors report e.g. -327.68 (soil temperature) when a value is missing
_INVALID_BELOW = -300.0


def degrees_to_compass(degrees: float) -> str:
    """Convert a direction in degrees to a 16-point compass key."""
    return COMPASS[round(degrees / 22.5) % 16]


def _to_float(raw: Any) -> float | None:
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if value != value or value <= _INVALID_BELOW:  # NaN or sentinel
        return None
    return value


@dataclass(frozen=True, kw_only=True)
class SensorCityEntityDescription(SensorEntityDescription):
    """Describes one Sensor City measurement."""

    attribute_key: str
    valid_range: tuple[float, float] | None = None
    value_fn: Callable[[float], Any] | None = None
    # Shown even when the measurement is older than the max age
    ignore_max_age: bool = False


def _measured_at(sensor_type: str) -> SensorCityEntityDescription:
    return SensorCityEntityDescription(
        key=f"{sensor_type}_measured_at",
        translation_key=f"{sensor_type}_measured_at",
        attribute_key="measured_at",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        ignore_max_age=True,
    )


def _battery(sensor_type: str, attribute_key: str) -> SensorCityEntityDescription:
    return SensorCityEntityDescription(
        key=f"{sensor_type}_battery_voltage",
        translation_key=f"{sensor_type}_battery_voltage",
        attribute_key=attribute_key,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=2,
        valid_range=(0, 10),
        ignore_max_age=True,
    )


def _wind_speed(key: str) -> SensorCityEntityDescription:
    return SensorCityEntityDescription(
        key=key,
        translation_key=key,
        attribute_key=key,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        valid_range=(0, 300),
    )


WIND_SENSORS: tuple[SensorCityEntityDescription, ...] = (
    _wind_speed("wind_average_kmh"),
    SensorCityEntityDescription(
        key="wind_direction_degree",
        translation_key="wind_direction_degree",
        attribute_key="wind_direction_degree",
        native_unit_of_measurement=DEGREE,
        device_class=SensorDeviceClass.WIND_DIRECTION,
        state_class=SensorStateClass.MEASUREMENT_ANGLE,
        suggested_display_precision=0,
        valid_range=(0, 360),
    ),
    SensorCityEntityDescription(
        key="wind_direction_text",
        translation_key="wind_direction_text",
        attribute_key="wind_direction_degree",
        device_class=SensorDeviceClass.ENUM,
        options=COMPASS,
        valid_range=(0, 360),
        value_fn=degrees_to_compass,
    ),
    _wind_speed("windgust_1s_kmh"),
    _wind_speed("windgust_3s_kmh"),
    SensorCityEntityDescription(
        key="wind_gust_direction_degree",
        translation_key="wind_gust_direction_degree",
        attribute_key="deg_1s_gust",
        native_unit_of_measurement=DEGREE,
        device_class=SensorDeviceClass.WIND_DIRECTION,
        state_class=SensorStateClass.MEASUREMENT_ANGLE,
        suggested_display_precision=0,
        valid_range=(0, 360),
        entity_registry_enabled_default=False,
    ),
    _measured_at(SENSOR_TYPE_WIND),
)

TEMPERATURE_SENSORS: tuple[SensorCityEntityDescription, ...] = (
    SensorCityEntityDescription(
        key="temp",
        translation_key="temp",
        attribute_key="temp",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        valid_range=(-50, 70),
    ),
    SensorCityEntityDescription(
        key="press",
        translation_key="press",
        attribute_key="press",
        native_unit_of_measurement=UnitOfPressure.PA,
        suggested_unit_of_measurement=UnitOfPressure.HPA,
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        valid_range=(80000, 110000),
    ),
    SensorCityEntityDescription(
        key="luftfeuchte",
        translation_key="luftfeuchte",
        attribute_key="luftfeuchte",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        valid_range=(0, 100),
    ),
    SensorCityEntityDescription(
        key="sonnenstrahlung",
        translation_key="sonnenstrahlung",
        attribute_key="sonnenstrahlung",
        native_unit_of_measurement=UnitOfIrradiance.WATTS_PER_SQUARE_METER,
        device_class=SensorDeviceClass.IRRADIANCE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        valid_range=(0, 2000),
    ),
    _battery(SENSOR_TYPE_TEMPERATURE, "batteriestatus"),
    _measured_at(SENSOR_TYPE_TEMPERATURE),
)


def _soil_layer(kind: str, layer: int) -> SensorCityEntityDescription:
    """Soil moisture/temperature for layer 1 (top) … 8 (bottom)."""
    depth = f"{(layer - 1) * 10 + 1:02d}"
    moisture = kind == "moisture"
    return SensorCityEntityDescription(
        key=f"soil_{kind}_{layer}",
        translation_key=f"soil_{kind}_layer",
        translation_placeholders={"layer": str(layer)},
        attribute_key=f"soil_{kind}_at_depth_{depth}",
        native_unit_of_measurement=PERCENTAGE
        if moisture
        else UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.MOISTURE
        if moisture
        else SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        valid_range=(0, 100) if moisture else (-40, 60),
        # The deeper layers are often not equipped (they report -5 / -327.68)
        entity_registry_enabled_default=layer <= 4,
    )


SOIL_SENSORS: tuple[SensorCityEntityDescription, ...] = (
    *(_soil_layer("moisture", layer) for layer in range(1, 9)),
    *(_soil_layer("temperature", layer) for layer in range(1, 9)),
    _battery(SENSOR_TYPE_SOIL, "battery_voltage"),
    _measured_at(SENSOR_TYPE_SOIL),
)

# Soil sensors with a single probe (e.g. SenseCap)
SOIL_SINGLE_SENSORS: tuple[SensorCityEntityDescription, ...] = (
    SensorCityEntityDescription(
        key="soil_moisture",
        translation_key="soil_moisture",
        attribute_key="bodenfeuchte",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.MOISTURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        valid_range=(0, 100),
    ),
    SensorCityEntityDescription(
        key="soil_temperature",
        translation_key="soil_temperature",
        attribute_key="bodentemperatur",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        valid_range=(-40, 60),
    ),
    SensorCityEntityDescription(
        key="soil_battery",
        translation_key="soil_battery",
        attribute_key="batteriestatus",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        valid_range=(0, 100),
        ignore_max_age=True,
    ),
    _measured_at(SENSOR_TYPE_SOIL),
)

RAIN_SENSORS: tuple[SensorCityEntityDescription, ...] = (
    SensorCityEntityDescription(
        key="rain_clicks",
        translation_key="rain_clicks",
        attribute_key="clicks",
        state_class=SensorStateClass.TOTAL_INCREASING,
        valid_range=(0, 1e9),
    ),
    _battery(SENSOR_TYPE_RAIN, "batteriestatus"),
    _measured_at(SENSOR_TYPE_RAIN),
)

WATER_LEVEL_SENSORS: tuple[SensorCityEntityDescription, ...] = (
    SensorCityEntityDescription(
        key="water_level",
        translation_key="water_level",
        attribute_key="pegel",
        native_unit_of_measurement=UnitOfLength.CENTIMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        valid_range=(0, 2000),
    ),
    _measured_at(SENSOR_TYPE_WATER_LEVEL),
)

SENSOR_MAP: dict[str, tuple[SensorCityEntityDescription, ...]] = {
    SENSOR_TYPE_WIND: WIND_SENSORS,
    SENSOR_TYPE_TEMPERATURE: TEMPERATURE_SENSORS,
    SENSOR_TYPE_SOIL: SOIL_SENSORS,
    SENSOR_TYPE_RAIN: RAIN_SENSORS,
    SENSOR_TYPE_WATER_LEVEL: WATER_LEVEL_SENSORS,
}


def _descriptions(
    sensor_type: str, record: dict[str, Any] | None
) -> tuple[SensorCityEntityDescription, ...]:
    """Entity descriptions for a device, depending on what it reports."""
    if (
        sensor_type == SENSOR_TYPE_SOIL
        and record is not None
        and not has_layered_soil_values(record)
        and (
            record.get("bodenfeuchte") is not None
            or record.get("bodentemperatur") is not None
        )
    ):
        return SOIL_SINGLE_SENSORS
    return SENSOR_MAP.get(sensor_type, ())


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SensorCityConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the sensors of one station."""
    coordinator = entry.runtime_data
    entities = [
        SensorCityEntity(coordinator, entry, device[CONF_DEVICE_ID], description)
        for device in entry.data[CONF_DEVICES]
        for description in _descriptions(
            device[CONF_SENSOR_TYPE], coordinator.data.get(device[CONF_DEVICE_ID])
        )
    ]

    # Remove entities of sensor types that were deselected via reconfigure
    registry = er.async_get(hass)
    wanted = {entity.unique_id for entity in entities}
    for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if reg_entry.domain == "sensor" and reg_entry.unique_id not in wanted:
            registry.async_remove(reg_entry.entity_id)

    async_add_entities(entities)


class SensorCityEntity(CoordinatorEntity[SensorCityCoordinator], SensorEntity):
    """One measurement from a Sensor City station."""

    entity_description: SensorCityEntityDescription
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(
        self,
        coordinator: SensorCityCoordinator,
        entry: SensorCityConfigEntry,
        device_id: str,
        description: SensorCityEntityDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._device_id = device_id
        # Same scheme as version 1, so existing entities keep their history
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            entry_type=DeviceEntryType.SERVICE,
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.data[CONF_STATION_NAME],
            manufacturer="Stadt Karlsruhe",
            model="Sensor City",
            configuration_url=DASHBOARD_URL,
        )

    @property
    def _record(self) -> dict[str, Any] | None:
        return (self.coordinator.data or {}).get(self._device_id)

    @property
    def available(self) -> bool:
        """Unavailable when there is no data or the data is too old."""
        if not super().available or (record := self._record) is None:
            return False
        if self.entity_description.ignore_max_age:
            return True
        measured_at = parse_timestamp(record.get("measured_at"))
        return (
            measured_at is not None
            and dt_util.utcnow() - measured_at <= self.coordinator.max_age
        )

    @property
    def native_value(self) -> Any:
        """Current value, or None if missing or implausible."""
        if (record := self._record) is None:
            return None
        description = self.entity_description
        raw = record.get(description.attribute_key)

        if description.device_class == SensorDeviceClass.TIMESTAMP:
            return parse_timestamp(raw)

        value = _to_float(raw)
        if value is None:
            return None
        if description.valid_range is not None:
            low, high = description.valid_range
            if not low <= value <= high:
                return None
        if description.value_fn is not None:
            return description.value_fn(value)
        return value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Static details that only exist for soil sensors."""
        if self.entity_description.key != f"{SENSOR_TYPE_SOIL}_measured_at":
            return None
        if (record := self._record) is None:
            return None
        attrs: dict[str, Any] = {}
        if record.get("baumart"):
            attrs["baumart"] = record["baumart"]
        installed: datetime | None = parse_timestamp(record.get("einbaudatum"))
        if installed is not None:
            attrs["einbaudatum"] = dt_util.as_local(installed).date().isoformat()
        return attrs or None
