"""The fixtures of ePiframe for plugins (``epiframe.plugins.testing``: the plugin
is the package ``weather_ePiframe`` whatever the name of the checkout folder,
the problems it reports go to a file of the test). The tests run in the time
zone of a frame (it changes at the end of March and October)."""

import os
import time
from datetime import datetime, timedelta
from typing import Any

import pytest

pytest_plugins = ["epiframe.plugins.testing"]

os.environ["TZ"] = "Europe/Warsaw"
time.tzset()


NOW = datetime(2026, 12, 30, 14, 20).astimezone()  # +01:00 in Warsaw
START = datetime(2026, 12, 30)
HOURS = 72
DAYS = 4


def _hours(count: int = HOURS) -> list[str]:
    return [
        (START + timedelta(hours=i)).isoformat(timespec="minutes") for i in range(count)
    ]


def _days() -> list[str]:
    return [(START + timedelta(days=i)).date().isoformat() for i in range(DAYS)]


def forecast_answer() -> dict[str, Any]:
    """An answer of the forecast for :data:`NOW` (rain in the evening)."""
    hours = range(HOURS)
    return {
        "latitude": 52.25,
        "longitude": 21.0,
        "generationtime_ms": 0.5,
        "utc_offset_seconds": 3600,
        "timezone": "Europe/Warsaw",
        "current": {
            "time": "2026-12-30T14:15",
            "interval": 900,
            "temperature_2m": 5.6,
            "apparent_temperature": 1.8,
            "relative_humidity_2m": 88,
            "weather_code": 61,
            "is_day": 1,
            "wind_speed_10m": 17.3,
            "wind_direction_10m": 250,
            "precipitation": 0.2,
            "pressure_msl": 1004.1,
            "cloud_cover": 100,
            "uv_index": 0.4,
        },
        "hourly_units": {"temperature_2m": "°C"},
        "hourly": {
            "time": _hours(),
            "temperature_2m": [3 + (i % 24) / 4 for i in hours],
            "apparent_temperature": [i % 24 / 4 for i in hours],
            "dew_point_2m": [1 + (i % 24) / 6 for i in hours],
            "relative_humidity_2m": [80 + i % 10 for i in hours],
            "weather_code": [(0, 2, 61, 71, 95, 45, 3, 51)[i % 8] for i in hours],
            "is_day": [int(8 <= i % 24 < 16) for i in hours],
            "wind_speed_10m": [10 + i % 7 for i in hours],
            "wind_gusts_10m": [20 + i % 9 for i in hours],
            "precipitation": [0.0 if i % 24 < 18 else 1.2 for i in hours],
            "snowfall": [0.4 if i % 24 > 21 else 0.0 for i in hours],
            "precipitation_probability": [i % 24 * 4 for i in hours],
            "pressure_msl": [1000 + i % 12 for i in hours],
            "cloud_cover": [100 - i % 24 * 4 for i in hours],
            "uv_index": [max(0.0, 3 - abs(12 - i % 24) / 2) for i in hours],
        },
        "daily": {
            "time": _days(),
            "weather_code": [61, 3, 71, 0],
            "temperature_2m_max": [6.4, 7.0, 2.5, -1.5],
            "temperature_2m_min": [3.6, 2.5, -0.5, -7.2],
            "precipitation_sum": [4.2, 0.0, 2.0, 0.0],
            "precipitation_probability_max": [90, 10, 60, 0],
            "wind_speed_10m_max": [25, 12, 18, 9],
            "uv_index_max": [0.9, 1.2, 0.8, 1.6],
            "sunrise": [f"{day}T07:45" for day in _days()],
            "sunset": [f"{day}T15:33" for day in _days()],
        },
    }


def air_answer() -> dict[str, Any]:
    """An answer of the air for :data:`NOW` (birch and grass in flower)."""
    hours = range(HOURS)
    return {
        "generationtime_ms": 0.3,
        "utc_offset_seconds": 3600,
        "current": {
            "time": "2026-12-30T14:00",
            "interval": 3600,
            "european_aqi": 37,
            "pm2_5": 11.4,
            "pm10": 14.5,
        },
        "hourly": {
            "time": _hours(),
            "european_aqi": [20 + i % 50 for i in hours],
            "pm2_5": [5 + i % 20 for i in hours],
            "pm10": [8 + i % 25 for i in hours],
            "alder_pollen": [0.0 for _ in hours],
            "birch_pollen": [120.0 for _ in hours],
            "grass_pollen": [8.0 for _ in hours],
            "mugwort_pollen": [None for _ in hours],
            "olive_pollen": [0.4 for _ in hours],
            "ragweed_pollen": [40.0 for _ in hours],
        },
    }


@pytest.fixture
def forecast() -> dict[str, Any]:
    return forecast_answer()


@pytest.fixture
def air() -> dict[str, Any]:
    return air_answer()
