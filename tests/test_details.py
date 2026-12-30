from datetime import datetime
from typing import Any

import pytest
from PIL import ImageChops

from epiframe.plugins.testing import MakeTile
from epiframe.tiles.model import Edge, Tile, TileSize
from epiframe.tiles.theme import ThemeName
from weather_ePiframe.conditions import GROUPS, TEXTS, condition
from weather_ePiframe.details import (
    DetailsPainter,
    Line,
    Part,
    decimal_degrees,
    pressure_text,
)
from weather_ePiframe.drawing import CODES, DASH, Context
from weather_ePiframe.levels import phrases
from weather_ePiframe.openmeteo import Current, Weather

NOW = datetime(2026, 12, 30, 14, 20).astimezone()
SHAPES = [
    (TileSize.SMALL, (1, 1)),
    (TileSize.WIDE, (2, 1)),
    (TileSize.LARGE, (2, 2)),
    (TileSize.CELLS, (3, 1)),
    (TileSize.CELLS, (1, 3)),
]


def draw(
    make_tile: MakeTile,
    weather: Weather,
    size: TileSize = TileSize.WIDE,
    cells: tuple[int, int] = (2, 1),
    *,
    metric: bool = True,
    language: str = "en",
) -> Tile:
    tile = make_tile(size, Edge.RIGHT, ThemeName.LIGHT, language, cells, kind="details")
    context = Context(weather, NOW, metric, phrases(language))
    DetailsPainter(tile, context).draw("details")
    return tile


def differs(first: Tile, second: Tile) -> bool:
    return ImageChops.difference(first.image, second.image).getbbox() is not None


@pytest.fixture
def weather(forecast: dict[str, Any], air: dict[str, Any]) -> Weather:
    return Weather.read(forecast, air)


def test_conditions_cover_the_icons() -> None:
    codes = [code for group in GROUPS for code in group]
    assert sorted(codes) == sorted(CODES)
    assert len(codes) == len(set(codes))


@pytest.mark.parametrize("language", sorted(TEXTS))
def test_conditions_complete(language: str) -> None:
    assert len(TEXTS[language]) == len(GROUPS)
    assert all(TEXTS[language])


def test_condition() -> None:
    assert condition(3, "en") == "Overcast"
    assert condition(3, "pl") == "Pochmurno"
    assert condition(99, "xx") == "Thunderstorm with hail"
    assert condition(42, "en") == ""
    assert condition(None, "en") == ""


def test_texts() -> None:
    assert decimal_degrees(4.04, True) == "4.0°C"
    assert decimal_degrees(-0.04, True) == "0.0°C"
    assert decimal_degrees(39.2, False) == "39.2°F"
    assert decimal_degrees(None, True) == DASH
    assert pressure_text(1019.4, True) == "1019 hPa"
    assert pressure_text(1019.4, False) == "30.10 inHg"
    assert pressure_text(None, True) == DASH


@pytest.mark.parametrize(("size", "cells"), SHAPES)
def test_draws(
    make_tile: MakeTile, weather: Weather, size: TileSize, cells: tuple[int, int]
) -> None:
    tile = draw(make_tile, weather, size, cells)
    assert differs(tile, draw(make_tile, Weather(), size, cells))


def test_lines(make_tile: MakeTile, weather: Weather) -> None:
    tile = make_tile(TileSize.WIDE, kind="details")
    painter = DetailsPainter(tile, Context(weather, NOW, True, phrases("en")))
    lines = painter._detail_lines(weather.current.values)
    assert [part.text for part in lines[0].parts if not part.icon] == [
        "5.6°C",
        "/",
        "88%",
    ]
    assert lines[0].main
    assert lines[1] == Line((Part("Light rain"),))
    assert lines[2].parts[1].text == "1004 hPa"
    assert lines[3].parts[1].text == "7:45"


def test_fewer_values(make_tile: MakeTile) -> None:
    """No humidity, no words (an unknown code), no pressure, no sun."""
    found = Weather(current=Current(NOW, {"temperature_2m": 3.0, "weather_code": 42}))
    full = Weather(current=Current(NOW, {"temperature_2m": 3.0, "weather_code": 3}))
    assert differs(draw(make_tile, found), draw(make_tile, full))


def test_imperial_and_language(make_tile: MakeTile, weather: Weather) -> None:
    metric = draw(make_tile, weather)
    assert differs(metric, draw(make_tile, weather, metric=False))
    assert differs(metric, draw(make_tile, weather, language="pl"))


def test_long_line_gets_smaller(make_tile: MakeTile, weather: Weather) -> None:
    """A narrow tile: the lines get smaller, the sun goes first."""
    narrow = draw(make_tile, weather, TileSize.CELLS, (1, 2))
    assert differs(narrow, draw(make_tile, Weather(), TileSize.CELLS, (1, 2)))
