from datetime import datetime, timedelta
from typing import Any

import pytest
from PIL import Image, ImageChops

from epiframe.plugins.testing import MakeTile
from epiframe.tiles.model import Edge, Tile, TileSize
from epiframe.tiles.theme import ThemeName
from epiframe.weather.stamp import ICONS
from weather_ePiframe.drawing import (
    DASH,
    KINDS,
    Context,
    WeatherPainter,
    air_values,
    cell_of,
    degrees,
    glyph,
    now_values,
    number,
    slots,
    split,
)
from weather_ePiframe.levels import phrases
from weather_ePiframe.openmeteo import Current, Weather

NOW = datetime(2026, 12, 30, 14, 20).astimezone()
SETTINGS = {
    "days": {"count": "auto"},
    "hours": {"count": "auto", "step": "1"},
    "meteogram": {"series": "temperature,precipitation,air", "hours": "48"},
    "pollen": {"plants": "alder,birch,grass,mugwort,olive,ragweed"},
}
SHAPES = [
    (TileSize.SMALL, (1, 1)),
    (TileSize.WIDE, (2, 1)),
    (TileSize.LARGE, (2, 2)),
    (TileSize.STRIP, (1, 1)),
    (TileSize.CELLS, (4, 1)),
    (TileSize.CELLS, (1, 3)),
    (TileSize.CELLS, (3, 2)),
]


@pytest.fixture
def weather(forecast: dict[str, Any], air: dict[str, Any]) -> Weather:
    return Weather.read(forecast, air)


def context(weather: Weather, now: datetime = NOW, **more: Any) -> Context:
    return Context(weather, now, True, phrases("en"), **more)


def draw(
    make_tile: MakeTile,
    kind: str,
    found: Context,
    size: TileSize = TileSize.LARGE,
    cells: tuple[int, int] = (2, 2),
    *,
    settings: dict[str, str] | None = None,
) -> Tile:
    chosen = SETTINGS.get(kind, {}) if settings is None else settings
    tile = make_tile(
        size, Edge.RIGHT, ThemeName.LIGHT, "en", cells, kind=kind, settings=chosen
    )
    WeatherPainter(tile, found).draw(kind)
    return tile


def differs(first: Tile, second: Tile) -> bool:
    return ImageChops.difference(first.image, second.image).getbbox() is not None


def blank(make_tile: MakeTile, kind: str) -> Tile:
    """The tile with no data: "No data"."""
    return draw(make_tile, kind, context(Weather()))


# ------------------------------------------------------------------- helpers


@pytest.mark.parametrize(
    ("code", "day", "icon"),
    [
        (0, True, "01d"),
        (0, False, "01n"),
        (3, True, "04d"),
        (45, True, "50d"),
        (53, True, "09d"),
        (53, False, "10n"),  # no rain icon in 09n
        (63, True, "10d"),
        (75, False, "13n"),
        (99, True, "11d"),
    ],
)
def test_glyph(code: int, day: bool, icon: str) -> None:
    assert glyph(code, day) == ICONS[icon]


def test_glyph_unknown() -> None:
    assert glyph(None) == ""
    assert glyph(42) == ""


def test_texts() -> None:
    assert degrees(5.5) == "6°"
    assert degrees(-0.5) == "-1°"
    assert degrees(None) == DASH
    assert number(17.3, " km/h") == "17 km/h"
    assert number(None, "%") == DASH


def test_split_and_slots() -> None:
    box = (0, 0, 100, 50)
    assert split(box, 0.3, across=True) == ((0, 0, 30, 50), (30, 0, 100, 50))
    assert split(box, 0.5, across=False) == ((0, 0, 100, 25), (0, 25, 100, 50))
    assert slots(box, 2, across=True) == [(0, 0, 50, 50), (50, 0, 100, 50)]
    assert slots(box, 2, across=False) == [(0, 0, 100, 25), (0, 25, 100, 50)]


def test_cell_of(make_tile: MakeTile) -> None:
    strip = make_tile(TileSize.STRIP, Edge.TOP)
    assert cell_of(strip) == strip.height
    cells = make_tile(TileSize.CELLS, cells=(3, 2))
    assert cell_of(cells) == cells.width // 3


def test_now_values(weather: Weather) -> None:
    assert now_values(weather, NOW) == weather.current.values
    later = NOW + timedelta(hours=5)  # "current" is old: the hour of the forecast
    values = now_values(weather, later)
    assert values is not None
    assert values["temperature_2m"] == weather.hourly.number("temperature_2m", 19)
    assert now_values(weather, NOW + timedelta(days=9)) is None


def test_now_values_leave_out_missing(weather: Weather) -> None:
    hourly = weather.hourly
    columns = dict(hourly.columns) | {"uv_index": [None] * len(hourly.times)}
    found = Weather(hourly=type(hourly)(hourly.times, columns))
    values = now_values(found, NOW)
    assert values is not None
    assert "uv_index" not in values


def test_air_values(weather: Weather) -> None:
    assert air_values(weather, NOW) == weather.air_now.values
    values = air_values(weather, NOW + timedelta(hours=5))
    assert values is not None
    assert values["european_aqi"] == weather.air.number("european_aqi", 19)
    assert "mugwort_pollen" not in values
    assert air_values(weather, NOW + timedelta(days=9)) is None


# --------------------------------------------------------------------- kinds


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize(("size", "cells"), SHAPES)
def test_every_kind_draws(
    make_tile: MakeTile,
    weather: Weather,
    kind: str,
    size: TileSize,
    cells: tuple[int, int],
) -> None:
    tile = draw(make_tile, kind, context(weather), size, cells)
    assert tile.image.size == (tile.width, tile.height)
    assert differs(tile, draw(make_tile, kind, context(Weather()), size, cells))


@pytest.mark.parametrize("kind", KINDS)
def test_no_data(make_tile: MakeTile, kind: str) -> None:
    assert not differs(blank(make_tile, kind), blank(make_tile, "unknown"))


def test_note(make_tile: MakeTile, weather: Weather) -> None:
    plain = draw(make_tile, "now", context(weather))
    noted = draw(make_tile, "now", context(weather, note="as of 30 Dec 12:00"))
    assert differs(plain, noted)


def test_now_unknown_weather(make_tile: MakeTile) -> None:
    found = Weather(current=Current(NOW, {"weather_code": 42, "temperature_2m": 3}))
    assert differs(draw(make_tile, "now", context(found)), blank(make_tile, "now"))


def test_now_without_current_values(make_tile: MakeTile, weather: Weather) -> None:
    found = Weather(current=Current(NOW, {"weather_code": 61}), hourly=weather.hourly)
    assert differs(draw(make_tile, "now", context(found)), blank(make_tile, "now"))


def test_today_without_sun(make_tile: MakeTile, forecast: dict[str, Any]) -> None:
    del forecast["daily"]["sunrise"], forecast["daily"]["precipitation_probability_max"]
    found = Weather.read(forecast, None)
    tile = draw(make_tile, "today", context(found), TileSize.WIDE, (2, 1))
    assert differs(tile, blank(make_tile, "today"))


def test_days_count(make_tile: MakeTile, weather: Weather) -> None:
    shape = (TileSize.CELLS, (4, 1))
    every = draw(make_tile, "days", context(weather), *shape)
    two = draw(make_tile, "days", context(weather), *shape, settings={"count": "2"})
    assert differs(every, two)


def test_days_not_today(make_tile: MakeTile, weather: Weather) -> None:
    later = context(weather, NOW + timedelta(days=30))
    assert not differs(draw(make_tile, "days", later), blank(make_tile, "days"))


def test_hours_step(make_tile: MakeTile, weather: Weather) -> None:
    shape = (TileSize.CELLS, (4, 1))
    one = draw(make_tile, "hours", context(weather), *shape)
    three = draw(
        make_tile,
        "hours",
        context(weather),
        *shape,
        settings={"count": "auto", "step": "3"},
    )
    assert differs(one, three)


def test_meteogram_series(make_tile: MakeTile, weather: Weather) -> None:
    shape = (TileSize.CELLS, (4, 2))
    found = context(weather)
    first = draw(
        make_tile,
        "meteogram",
        found,
        *shape,
        settings={"series": "temperature", "hours": "24"},
    )
    other = draw(
        make_tile,
        "meteogram",
        found,
        *shape,
        settings={"series": "clouds,pm10", "hours": "168"},
    )
    assert differs(first, other)


def test_meteogram_without_series(make_tile: MakeTile, weather: Weather) -> None:
    tile = draw(make_tile, "meteogram", context(weather), settings={"series": ""})
    assert not differs(tile, blank(make_tile, "meteogram"))


def test_meteogram_without_air(make_tile: MakeTile, forecast: dict[str, Any]) -> None:
    found = context(Weather.read(forecast, None))
    tile = draw(make_tile, "meteogram", found, settings={"series": "air,temperature"})
    assert differs(tile, blank(make_tile, "meteogram"))


def test_meteogram_flat(make_tile: MakeTile, forecast: dict[str, Any]) -> None:
    hours = len(forecast["hourly"]["time"])
    forecast["hourly"]["precipitation"] = [0.0] * hours
    forecast["hourly"]["temperature_2m"] = [1.0] * hours
    found = context(Weather.read(forecast, None))
    tile = draw(
        make_tile, "meteogram", found, settings={"series": "temperature,precipitation"}
    )
    assert differs(tile, blank(make_tile, "meteogram"))


@pytest.mark.parametrize(("aqi", "high"), [(37, False), (75, True)])
def test_air_levels(
    make_tile: MakeTile, weather: Weather, aqi: float, high: bool
) -> None:
    found = Weather(air_now=Current(NOW, {"european_aqi": aqi}))
    tile = draw(make_tile, "air", context(found), TileSize.SMALL, (1, 1))
    assert differs(tile, blank(make_tile, "air"))


def test_air_without_index(make_tile: MakeTile) -> None:
    found = Weather(air_now=Current(NOW, {"pm10": 12}))
    assert not differs(draw(make_tile, "air", context(found)), blank(make_tile, "air"))


def test_pollen_chosen(make_tile: MakeTile, weather: Weather) -> None:
    every = draw(make_tile, "pollen", context(weather))
    grass = draw(make_tile, "pollen", context(weather), settings={"plants": "grass"})
    alder = draw(make_tile, "pollen", context(weather), settings={"plants": "alder"})
    assert differs(every, grass)
    assert differs(grass, alder)  # alder: no pollen
    assert differs(alder, blank(make_tile, "pollen"))


def test_uv_high(make_tile: MakeTile, weather: Weather) -> None:
    low = draw(make_tile, "uv", context(weather))
    found = Weather(current=Current(NOW, {"uv_index": 9}))  # no daily: no "max"
    high = draw(make_tile, "uv", context(found))
    assert differs(low, high)


def test_uv_without_index(make_tile: MakeTile) -> None:
    found = Weather(current=Current(NOW, {"temperature_2m": 3}))
    assert not differs(draw(make_tile, "uv", context(found)), blank(make_tile, "uv"))


def test_dark_and_clear(make_tile: MakeTile, weather: Weather) -> None:
    for theme in (ThemeName.DARK, ThemeName.CLEAR):
        tile = make_tile(TileSize.SMALL, theme=theme, kind="now")
        WeatherPainter(tile, context(weather)).draw("now")
        assert isinstance(tile.image, Image.Image)
