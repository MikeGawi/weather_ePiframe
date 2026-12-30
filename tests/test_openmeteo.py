from datetime import date, datetime, timedelta, timezone
from typing import Any

import pytest

from weather_ePiframe.openmeteo import (
    AIR_URL,
    FORECAST_DAYS,
    FORECAST_URL,
    Current,
    Place,
    Table,
    Weather,
    air_request,
    forecast_request,
    local_time,
    same,
    zone_of,
)

ZONE = timezone(timedelta(hours=1))
PLACE = Place(52.23, 21.01)


def test_forecast_request() -> None:
    request = forecast_request(PLACE, metric=True)
    params = dict(request.params or {})
    assert request.url == FORECAST_URL
    assert params["latitude"] == "52.23"
    assert params["longitude"] == "21.01"
    assert params["timezone"] == "auto"
    assert params["forecast_days"] == str(FORECAST_DAYS)
    assert "temperature_2m" in params["current"].split(",")
    assert "sunrise" in params["daily"].split(",")
    assert "temperature_unit" not in params


def test_forecast_request_imperial() -> None:
    params = dict(forecast_request(PLACE, metric=False).params or {})
    assert params["temperature_unit"] == "fahrenheit"
    assert params["wind_speed_unit"] == "mph"
    assert params["precipitation_unit"] == "inch"


def test_air_request() -> None:
    request = air_request(PLACE)
    params = dict(request.params or {})
    assert request.url == AIR_URL
    assert params["current"] == "european_aqi,pm2_5,pm10"
    assert "birch_pollen" in params["hourly"].split(",")
    assert params["forecast_days"] == "4"


def test_table(forecast: dict[str, Any]) -> None:
    table = Table.read(forecast, "hourly", ZONE)
    assert table.times[0] == datetime(2026, 12, 30, tzinfo=ZONE)
    assert table.units == {"temperature_2m": "°C"}
    assert table.number("temperature_2m", 0) == 3.0
    assert table.number("temperature_2m", 999) is None
    assert table.number("temperature_2m", -1) is None
    assert table.number("unknown", 0) is None
    assert table.hour_at(datetime(2026, 12, 30, 14, 20, tzinfo=ZONE)) == 14
    assert table.hour_at(datetime(2027, 1, 30, tzinfo=ZONE)) is None


def test_table_days(forecast: dict[str, Any]) -> None:
    table = Table.read(forecast, "daily", ZONE)
    assert table.day_of(date(2026, 12, 31)) == 1
    assert table.day_of(date(2027, 2, 1)) is None
    assert table.moment("sunrise", 0) == datetime(2026, 12, 30, 7, 45, tzinfo=ZONE)
    assert table.moment("temperature_2m_max", 0) is None  # a number
    assert table.units == {}


def test_table_wrong_moment() -> None:
    answer = {"daily": {"time": ["2026-12-30"], "sunrise": ["soon"]}}
    assert Table.read(answer, "daily", ZONE).moment("sunrise", 0) is None


@pytest.mark.parametrize(
    "answer",
    [
        {},
        {"hourly": []},
        {"hourly": {"temperature_2m": [1]}},
        {"hourly": {"time": ["yesterday"]}},
        {"hourly": {"time": [12]}},
    ],
)
def test_table_wrong(answer: dict[str, Any]) -> None:
    assert Table.read(answer, "hourly", ZONE) == Table()


def test_table_leaves_out_wrong_columns() -> None:
    answer = {"hourly": {"time": ["2026-12-30T00:00"], "a": [1], "b": "x"}}
    assert set(Table.read(answer, "hourly", ZONE).columns) == {"a"}


def test_local_time() -> None:
    assert local_time("2026-12-30", ZONE) == datetime(2026, 12, 30, tzinfo=ZONE)


@pytest.mark.parametrize(
    ("answer", "hours"),
    [({"utc_offset_seconds": 7200}, 2), ({"utc_offset_seconds": "x"}, 0), ({}, 0)],
)
def test_zone_of(answer: dict[str, Any], hours: int) -> None:
    assert zone_of(answer) == timezone(timedelta(hours=hours))


def test_current(forecast: dict[str, Any]) -> None:
    current = Current.read(forecast, ZONE)
    assert current.time == datetime(2026, 12, 30, 14, 15, tzinfo=ZONE)
    assert current.values["temperature_2m"] == 5.6
    assert "interval" not in current.values


@pytest.mark.parametrize("answer", [{}, {"current": 1}, {"current": {"time": "x"}}])
def test_current_wrong(answer: dict[str, Any]) -> None:
    assert Current.read(answer, ZONE) == Current()


def test_weather(forecast: dict[str, Any], air: dict[str, Any]) -> None:
    weather = Weather.read(forecast, air)
    assert weather.current.values["weather_code"] == 61
    assert len(weather.hourly.times) == 72
    assert len(weather.daily.times) == 4
    assert weather.air_now.values["european_aqi"] == 37
    assert weather.air.number("birch_pollen", 0) == 120


def test_weather_without_data() -> None:
    assert Weather.read(None, "wrong") == Weather()


def test_same(forecast: dict[str, Any]) -> None:
    again = forecast | {"generationtime_ms": 9.9}
    assert same(forecast, again)
    assert not same(forecast, forecast | {"current": {}})
    assert same(None, None)
    assert not same(None, forecast)
    assert same((forecast, None), (again, None))
