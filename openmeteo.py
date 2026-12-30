"""Open-Meteo: the forecast and the air quality of a place.

No key; free for non-commercial use (e.g. home automation), at most 10,000
requests a day from one address; the data under CC BY 4.0 (weather data by
Open-Meteo.com, the air quality of the Copernicus Atmosphere Monitoring Service,
CAMS). The plugin asks for both at its refresh, so a few dozen requests a day.

The answers are kept as they came (``forecast.json``, ``air.json`` in the
plugin's folder) and read into a :class:`Weather`: the current values, the
hourly and the daily ones, the air hour by hour. Times are in the time zone of
the place (``timezone=auto``).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta, timezone, tzinfo
from typing import Any

from epiframe.plugins.network import Request

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
FORECAST_DAYS = 16  # the most Open-Meteo gives
AIR_DAYS = 4  # the European air forecast (and the pollen) has 4 days

CURRENT = (
    "temperature_2m",
    "apparent_temperature",
    "relative_humidity_2m",
    "weather_code",
    "is_day",
    "wind_speed_10m",
    "wind_direction_10m",
    "precipitation",
    "pressure_msl",
    "cloud_cover",
    "uv_index",
)
HOURLY = (
    "temperature_2m",
    "apparent_temperature",
    "dew_point_2m",
    "relative_humidity_2m",
    "weather_code",
    "is_day",
    "wind_speed_10m",
    "wind_gusts_10m",
    "precipitation",
    "snowfall",
    "precipitation_probability",
    "pressure_msl",
    "cloud_cover",
    "uv_index",
)
DAILY = (
    "weather_code",
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "precipitation_probability_max",
    "wind_speed_10m_max",
    "uv_index_max",
    "sunrise",
    "sunset",
)
POLLEN = (
    "alder_pollen",
    "birch_pollen",
    "grass_pollen",
    "mugwort_pollen",
    "olive_pollen",
    "ragweed_pollen",
)
AIR = ("european_aqi", "pm2_5", "pm10", *POLLEN)

IMPERIAL = {
    "temperature_unit": "fahrenheit",
    "wind_speed_unit": "mph",
    "precipitation_unit": "inch",
}

Value = float | str | None


@dataclass(frozen=True)
class Place:
    latitude: float
    longitude: float

    @property
    def params(self) -> dict[str, str]:
        return {"latitude": str(self.latitude), "longitude": str(self.longitude)}


def forecast_request(place: Place, metric: bool) -> Request:
    """The forecast of ``place`` for :data:`FORECAST_DAYS` days (``metric``:
    degrees Celsius, km/h, mm; else Fahrenheit, mph, inches)."""
    params = place.params | {
        "current": ",".join(CURRENT),
        "hourly": ",".join(HOURLY),
        "daily": ",".join(DAILY),
        "timezone": "auto",
        "forecast_days": str(FORECAST_DAYS),
    }
    return Request(FORECAST_URL, params | ({} if metric else IMPERIAL))


def air_request(place: Place) -> Request:
    """The air quality and the pollen of ``place`` (the pollen: Europe only, in
    its season)."""
    params = place.params | {
        "current": ",".join(AIR[:3]),
        "hourly": ",".join(AIR),
        "timezone": "auto",
        "forecast_days": str(AIR_DAYS),
    }
    return Request(AIR_URL, params)


# ---------------------------------------------------------------- the answers


@dataclass(frozen=True)
class Table:
    """Values by time: the ``hourly`` or ``daily`` part of an answer."""

    times: tuple[datetime, ...] = ()
    columns: Mapping[str, Sequence[Value]] = field(default_factory=dict)
    units: Mapping[str, str] = field(default_factory=dict)

    @classmethod
    def read(cls, answer: Mapping[str, Any], part: str, zone: tzinfo) -> "Table":
        """The ``part`` of ``answer``; empty when it is missing or wrong."""
        block = answer.get(part)
        if not isinstance(block, Mapping) or not isinstance(block.get("time"), list):
            return cls()
        try:
            times = tuple(local_time(text, zone) for text in block["time"])
        except (TypeError, ValueError):
            return cls()
        columns = {
            name: values
            for name, values in block.items()
            if name != "time" and isinstance(values, list)
        }
        return cls(times, columns, _units(answer.get(f"{part}_units")))

    def number(self, name: str, index: int) -> float | None:
        value = self._value(name, index)
        return float(value) if isinstance(value, int | float) else None

    def moment(self, name: str, index: int) -> datetime | None:
        """A time given as a value (``sunrise``, ``sunset``)."""
        value = self._value(name, index)
        if not isinstance(value, str):
            return None
        try:
            return local_time(value, self.times[index].tzinfo or UTC)
        except ValueError:
            return None

    def _value(self, name: str, index: int) -> Value:
        values = self.columns.get(name, ())
        return values[index] if 0 <= index < len(values) else None

    def hour_at(self, moment: datetime) -> int | None:
        """The index of the hour ``moment`` is in (``None``: outside)."""
        hour = moment.replace(minute=0, second=0, microsecond=0)
        return next((i for i, time in enumerate(self.times) if time == hour), None)

    def day_of(self, day: date) -> int | None:
        return next((i for i, t in enumerate(self.times) if t.date() == day), None)


def _units(block: object) -> dict[str, str]:
    if not isinstance(block, Mapping):
        return {}
    return {str(name): str(unit) for name, unit in block.items()}


def local_time(text: str, zone: tzinfo) -> datetime:
    """``2026-12-30T15:00`` or ``2026-12-30`` in ``zone``."""
    return datetime.fromisoformat(text).replace(tzinfo=zone)


def zone_of(answer: Mapping[str, Any]) -> tzinfo:
    """The time zone of an answer (its offset from UTC)."""
    offset = answer.get("utc_offset_seconds")
    seconds = offset if isinstance(offset, int) else 0
    return timezone(timedelta(seconds=seconds))


@dataclass(frozen=True)
class Current:
    """The values of ``current``: by name, and their time."""

    time: datetime | None = None
    values: Mapping[str, float] = field(default_factory=dict)

    @classmethod
    def read(cls, answer: Mapping[str, Any], zone: tzinfo) -> "Current":
        block = answer.get("current")
        if not isinstance(block, Mapping):
            return cls()
        try:
            time = local_time(str(block.get("time")), zone)
        except ValueError:
            return cls()
        values = {
            str(name): float(value)
            for name, value in block.items()
            if isinstance(value, int | float) and name != "interval"
        }
        return cls(time, values)


@dataclass(frozen=True)
class Weather:
    """What the tiles draw: the forecast (``current``, ``hourly``, ``daily``) and
    the air (``air_now``, ``air``)."""

    current: Current = field(default_factory=Current)
    hourly: Table = field(default_factory=Table)
    daily: Table = field(default_factory=Table)
    air_now: Current = field(default_factory=Current)
    air: Table = field(default_factory=Table)

    @classmethod
    def read(cls, forecast: object, air: object) -> "Weather":
        """The kept answers (``None`` or anything wrong: nothing of it)."""
        forecast = forecast if isinstance(forecast, Mapping) else {}
        air = air if isinstance(air, Mapping) else {}
        zone, air_zone = zone_of(forecast), zone_of(air)
        return cls(
            Current.read(forecast, zone),
            Table.read(forecast, "hourly", zone),
            Table.read(forecast, "daily", zone),
            Current.read(air, air_zone),
            Table.read(air, "hourly", air_zone),
        )


def same(first: object, second: object) -> bool:
    """Whether two answers (or tuples of them) have the same data, not counting
    the time Open-Meteo took to make them."""
    return _data(first) == _data(second)


def _data(answer: object) -> object:
    if isinstance(answer, tuple):
        return tuple(_data(one) for one in answer)
    if not isinstance(answer, Mapping):
        return answer
    return {
        name: value for name, value in answer.items() if name != "generationtime_ms"
    }
