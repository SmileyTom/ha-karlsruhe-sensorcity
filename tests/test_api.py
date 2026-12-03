"""Tests for the Geoportal client."""

from __future__ import annotations

import pytest

from custom_components.karlsruhe_sensorcity.api import (
    SensorCityClient,
    SensorCityConnectionError,
    SensorCityError,
    sql_string,
    station_key,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .conftest import STATION_154, TEMP_ID, WIND_ID, device_list, layer_url, wind_record


def test_helpers() -> None:
    assert sql_string("O'Brien") == "'O''Brien'"
    assert station_key(STATION_154) == "154_zundhutle_sudtangente"


async def test_stations_grouped(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(layer_url(1), json=device_list())
    client = SensorCityClient(async_get_clientsession(hass))
    stations = await client.async_get_stations()

    assert len(stations) == 3
    station = stations[station_key(STATION_154)]
    assert station.sensor_types == ["wind", "temperature"]
    assert station.devices["wind"].device_id == WIND_ID
    assert station.devices["temperature"].device_id == TEMP_ID
    assert station.district == "Durlach"
    assert station.distance_km(48.99, 8.45) == pytest.approx(0, abs=0.01)


async def test_latest_and_errors(hass: HomeAssistant, aioclient_mock) -> None:
    client = SensorCityClient(async_get_clientsession(hass))

    aioclient_mock.get(layer_url(5), json=wind_record())
    record = await client.async_get_latest("wind", WIND_ID)
    assert record["wind_average_kmh"] == 6.048
    assert aioclient_mock.mock_calls[-1][1].query["where"] == f"device_id = '{WIND_ID}'"

    with pytest.raises(SensorCityError):
        await client.async_get_latest("wind", "x' OR '1'='1")

    aioclient_mock.clear_requests()
    aioclient_mock.get(layer_url(5), json={"error": {"code": 400, "message": "bad"}})
    with pytest.raises(SensorCityError):
        await client.async_get_latest("wind", WIND_ID)

    aioclient_mock.clear_requests()
    aioclient_mock.get(layer_url(5), exc=TimeoutError())
    with pytest.raises(SensorCityConnectionError):
        await client.async_get_latest("wind", WIND_ID)
