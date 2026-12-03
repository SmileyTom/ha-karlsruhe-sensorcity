"""Tests for setup, migration and sensors."""

from __future__ import annotations

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.karlsruhe_sensorcity.const import CONF_DEVICES, DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ATTRIBUTION, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .conftest import (
    SOIL_ID,
    STATION_154,
    WIND_ID,
    device_list,
    layer_url,
    soil_record,
    wind_record,
)


def _v1_entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        version=1,
        unique_id="154_wind",
        title=STATION_154,
        data={
            "name_prefix": "154",
            "sensor_type": "wind",
            "station_name": STATION_154,
            "beschreibung": "Wind-Sensor",
        },
    )


async def test_migration_from_v1_keeps_entities(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get(layer_url(1), json=device_list())
    aioclient_mock.get(layer_url(5), json=wind_record())
    entry = _v1_entry()
    entry.add_to_hass(hass)

    # Entity created by version 1.x
    registry = er.async_get(hass)
    old = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{entry.entry_id}_wind_average_kmh",
        config_entry=entry,
        suggested_object_id="154_windgeschwindigkeit",
    )

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert entry.version == 2
    assert entry.unique_id == "154_zundhutle_sudtangente"
    assert entry.data[CONF_DEVICES] == [{"sensor_type": "wind", "device_id": WIND_ID}]

    state = hass.states.get(old.entity_id)
    assert state is not None
    assert float(state.state) == 6.048
    assert state.attributes[ATTR_ATTRIBUTION].startswith("Datenquelle: Stadt Karlsruhe")

    text = hass.states.get("sensor.154_zundhutle_sudtangente_wind_direction_text")
    assert text.state == "no"  # 34° -> NO (translated in the UI)
    direction = hass.states.get("sensor.154_zundhutle_sudtangente_wind_direction")
    assert direction.attributes["device_class"] == "wind_direction"
    assert direction.attributes["state_class"] == "measurement_angle"


async def test_stale_data_unavailable(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(layer_url(1), json=device_list())
    aioclient_mock.get(layer_url(5), json=wind_record(minutes_ago=3 * 60))
    entry = _v1_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("sensor.154_zundhutle_sudtangente_wind_speed_average")
    assert state.state == STATE_UNAVAILABLE
    # The timestamp sensor still shows when the last value arrived
    measured = hass.states.get("sensor.154_zundhutle_sudtangente_last_measurement_wind")
    assert measured.state != STATE_UNAVAILABLE


async def test_setup_retry_when_unreachable(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get(layer_url(1), exc=TimeoutError())
    entry = _v1_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_soil_invalid_values(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(layer_url(4), json=soil_record())
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        unique_id="064_rintheimer_hauptstrasse",
        title="064 - Rintheimer Hauptstraße",
        data={
            "station_key": "064_rintheimer_hauptstrasse",
            "station_name": "064 - Rintheimer Hauptstraße",
            CONF_DEVICES: [{"sensor_type": "soil", "device_id": SOIL_ID}],
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    prefix = "sensor.064_rintheimer_hauptstrasse"
    assert float(hass.states.get(f"{prefix}_soil_moisture_layer_1").state) == 60.09
    assert float(hass.states.get(f"{prefix}_soil_temperature_layer_1").state) == 7.18
    assert (
        float(hass.states.get(f"{prefix}_battery_voltage_soil_sensor").state) == 3.039
    )
    measured = hass.states.get(f"{prefix}_last_measurement_soil")
    assert measured.attributes["baumart"] == "Fraxinus americana"
    # Deep layers are disabled by default
    registry = er.async_get(hass)
    layer6 = registry.async_get(f"{prefix}_soil_moisture_layer_6")
    assert (
        layer6 is not None
        and layer6.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    )


async def test_single_probe_soil_sensor(hass: HomeAssistant, aioclient_mock) -> None:
    """SenseCap sensors have no per-depth values; data comes from layer 1."""
    sensecap = "8fcde1bc-ad52-40fb-8ae5-4a4dc6aabc9b"
    aioclient_mock.get(
        layer_url(4),
        json={"features": [{"attributes": {"device_id": sensecap, "measured_at": 1}}]},
    )
    record = soil_record()["features"][0]["attributes"]
    aioclient_mock.get(
        layer_url(1),
        json={
            "features": [
                {
                    "attributes": {
                        "device_id": sensecap,
                        "measured_at": record["measured_at"],
                        "bodenfeuchte": 8.2,
                        "bodentemperatur": 5.9,
                        "batteriestatus": 100,
                    }
                }
            ]
        },
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        unique_id="sensecap_lbb_60",
        title="SenseCap LBB (60)",
        data={
            "station_key": "sensecap_lbb_60",
            "station_name": "SenseCap LBB (60)",
            CONF_DEVICES: [{"sensor_type": "soil", "device_id": sensecap}],
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert float(hass.states.get("sensor.sensecap_lbb_60_soil_moisture").state) == 8.2
    assert (
        float(hass.states.get("sensor.sensecap_lbb_60_soil_temperature").state) == 5.9
    )
    assert (
        float(hass.states.get("sensor.sensecap_lbb_60_battery_soil_sensor").state)
        == 100
    )
    assert hass.states.get("sensor.sensecap_lbb_60_soil_moisture_layer_1") is None


async def test_diagnostics(hass: HomeAssistant, aioclient_mock) -> None:
    from custom_components.karlsruhe_sensorcity.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    aioclient_mock.get(layer_url(1), json=device_list())
    aioclient_mock.get(layer_url(5), json=wind_record())
    entry = _v1_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["coordinator"]["last_update_success"] is True
    assert WIND_ID in diag["data"]
