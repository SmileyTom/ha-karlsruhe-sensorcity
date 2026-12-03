"""Tests for the config flow."""

from __future__ import annotations

from unittest.mock import patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.karlsruhe_sensorcity.const import (
    CONF_DEVICES,
    CONF_MAX_AGE,
    CONF_SCAN_INTERVAL,
    CONF_STATION_KEY,
    DOMAIN,
)
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .conftest import (
    STATION_154,
    TEMP155_ID,
    TEMP_ID,
    WIND_ID,
    device_list,
    layer_url,
    temp_record,
    wind_record,
)

KEY_154 = "154_zundhutle_sudtangente"


def _mock_all(aioclient_mock) -> None:
    aioclient_mock.get(layer_url(1), json=device_list())
    aioclient_mock.get(layer_url(2), json=temp_record())
    aioclient_mock.get(layer_url(5), json=wind_record())


async def test_full_flow(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_all(aioclient_mock)
    hass.config.latitude, hass.config.longitude = 48.99, 8.46

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"sensor_type": "wind"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "station"
    options = result["data_schema"].schema["station"].config["options"]
    assert [o["value"] for o in options] == [KEY_154]
    assert (
        "Wind, Temperatur" in options[0]["label"]
        or "wind, temperature" in options[0]["label"]
    )
    assert "km" in options[0]["label"]

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"station": KEY_154}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == STATION_154
    assert result["result"].unique_id == KEY_154
    assert result["data"][CONF_DEVICES] == [
        {"sensor_type": "wind", "device_id": WIND_ID},
        {"sensor_type": "temperature", "device_id": TEMP_ID},
    ]
    await hass.async_block_till_done()


async def test_cannot_connect(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(layer_url(1), exc=TimeoutError())
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_configured_devices_hidden_and_extended(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """A station whose wind sensor is set up only offers its temperature sensor."""
    _mock_all(aioclient_mock)
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        unique_id=KEY_154,
        title=STATION_154,
        data={
            CONF_STATION_KEY: KEY_154,
            "station_name": STATION_154,
            CONF_DEVICES: [{"sensor_type": "wind", "device_id": WIND_ID}],
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    # No wind station left -> wind is not offered
    assert result["data_schema"].schema["sensor_type"].config["options"] == [
        "temperature",
        "soil",
    ]

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"sensor_type": "temperature"}
    )
    values = [
        o["value"] for o in result["data_schema"].schema["station"].config["options"]
    ]
    assert KEY_154 in values

    with patch(
        "custom_components.karlsruhe_sensorcity.async_setup_entry", return_value=True
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"station": KEY_154}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "devices_added"
    assert entry.data[CONF_DEVICES] == [
        {"sensor_type": "wind", "device_id": WIND_ID},
        {"sensor_type": "temperature", "device_id": TEMP_ID},
    ]


async def test_reconfigure(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_all(aioclient_mock)
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        unique_id=KEY_154,
        title=STATION_154,
        data={
            CONF_STATION_KEY: KEY_154,
            "station_name": STATION_154,
            CONF_DEVICES: [
                {"sensor_type": "wind", "device_id": WIND_ID},
                {"sensor_type": "temperature", "device_id": TEMP_ID},
            ],
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.154_zundhutle_sudtangente_temperature") is not None

    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"sensor_types": []}
    )
    assert result["errors"] == {"sensor_types": "no_sensor_selected"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"sensor_types": ["wind"]}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.data[CONF_DEVICES] == [{"sensor_type": "wind", "device_id": WIND_ID}]
    # Temperature entities are gone
    assert hass.states.get("sensor.154_zundhutle_sudtangente_temperature") is None


async def test_options(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_all(aioclient_mock)
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        unique_id="155_steinkreuzstrasse",
        title="155 - Steinkreuzstraße",
        data={
            CONF_STATION_KEY: "155_steinkreuzstrasse",
            "station_name": "155 - Steinkreuzstraße",
            CONF_DEVICES: [{"sensor_type": "temperature", "device_id": TEMP155_ID}],
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 15, CONF_MAX_AGE: 6}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options == {CONF_SCAN_INTERVAL: 15, CONF_MAX_AGE: 6}
    assert entry.runtime_data.update_interval.total_seconds() == 900
