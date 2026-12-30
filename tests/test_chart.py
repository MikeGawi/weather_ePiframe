from datetime import datetime, timedelta
from typing import Any

import pytest
from PIL import ImageChops

from epiframe.plugins.testing import MakeTile
from epiframe.tiles.model import Edge, Tile, TileSize
from epiframe.tiles.theme import ThemeName
from weather_ePiframe.chart import PANELS, ChartPainter, Scale, tick_text
from weather_ePiframe.drawing import Context
from weather_ePiframe.levels import phrases
from weather_ePiframe.openmeteo import Weather

NOW = datetime(2026, 12, 30, 14, 20).astimezone()
EVERY = ",".join(PANELS)
SHAPES = [
    (TileSize.SMALL, (1, 1)),
    (TileSize.WIDE, (2, 1)),
    (TileSize.LARGE, (2, 2)),
    (TileSize.STRIP, (1, 1)),
    (TileSize.CELLS, (3, 2)),
    (TileSize.CELLS, (5, 3)),
]


def draw(  # noqa: PLR0917 - the shape of the tile
    make_tile: MakeTile,
    weather: Weather,
    size: TileSize = TileSize.CELLS,
    cells: tuple[int, int] = (5, 3),
    panels: str = EVERY,
    hours: str = "48",
    *,
    metric: bool = True,
    theme: ThemeName = ThemeName.LIGHT,
) -> Tile:
    settings = {"panels": panels, "hours": hours}
    tile = make_tile(
        size, Edge.TOP, theme, "en", cells, kind="chart", settings=settings
    )
    ChartPainter(tile, Context(weather, NOW, metric, phrases("en"))).draw("chart")
    return tile


def differs(first: Tile, second: Tile) -> bool:
    return ImageChops.difference(first.image, second.image).getbbox() is not None


@pytest.fixture
def weather(forecast: dict[str, Any]) -> Weather:
    return Weather.read(forecast, None)


@pytest.mark.parametrize(
    ("values", "ticks", "floor", "scale"),
    [
        ([1.0, 9.0], 4, None, Scale(0, 10, 2)),
        ([0.0, 7.0], 3, None, Scale(0, 7.5, 2.5)),
        ([-3.2, 6.4], 5, None, Scale(-4, 8, 2)),
        ([0.0, 0.3], 3, 0, Scale(0, 0.3, 0.1)),
        ([1012.0, 1012.0], 3, None, Scale(1012, 1013, 1)),
        ([None, 5.0], 2, 0, Scale(0, 5, 2.5)),
    ],
)
def test_scale(
    values: list[float | None], ticks: int, floor: float | None, scale: Scale
) -> None:
    found = Scale.of(values, ticks, floor=floor)
    assert found.low == pytest.approx(scale.low)
    assert found.high == pytest.approx(scale.high)
    assert found.step == pytest.approx(scale.step)


def test_scale_without_values() -> None:
    assert Scale.of([None, None], 3) == Scale(0, 1, 1)


def test_scale_of_whole_steps() -> None:
    assert Scale.of([0.0, 7.0], 3, steps=(1, 2, 5, 10)).step == 5


def test_scale_ticks_and_parts() -> None:
    scale = Scale(0, 10, 5)
    assert scale.ticks == [0, 5, 10]
    assert scale.part(5) == 0.5
    assert scale.part(-3) == 0  # outside: at the edge
    assert scale.part(30) == 1


def test_tick_text() -> None:
    assert tick_text(5.0, 1) == "5"
    assert tick_text(2.5, 2.5) == "2.5"
    assert tick_text(0.25, 0.05) == "0.25"
    assert tick_text(-0.0, 5) == "0"


@pytest.mark.parametrize(("size", "cells"), SHAPES)
def test_draws(
    make_tile: MakeTile, weather: Weather, size: TileSize, cells: tuple[int, int]
) -> None:
    tile = draw(make_tile, weather, size, cells)
    assert differs(tile, draw(make_tile, Weather(), size, cells))


@pytest.mark.parametrize("hours", ["24", "72", "120", "168"])
def test_hours(make_tile: MakeTile, forecast: dict[str, Any], hours: str) -> None:
    longer = forecast_of(forecast, 170)
    assert differs(
        draw(make_tile, longer, hours=hours), draw(make_tile, longer, hours="48")
    )


def forecast_of(forecast: dict[str, Any], count: int) -> Weather:
    """The answer with ``count`` hours (the sample repeated)."""
    hourly = forecast["hourly"]
    start = datetime.fromisoformat(hourly["time"][0])
    times = [
        (start + timedelta(hours=n)).isoformat(timespec="minutes") for n in range(count)
    ]
    columns = {
        name: [values[n % len(values)] for n in range(count)]
        for name, values in hourly.items()
        if name != "time"
    }
    return Weather.read(forecast | {"hourly": {"time": times, **columns}}, None)


@pytest.mark.parametrize("panel", PANELS)
def test_each_panel(make_tile: MakeTile, weather: Weather, panel: str) -> None:
    assert differs(draw(make_tile, weather, panels=panel), draw(make_tile, weather))


def test_no_panel(make_tile: MakeTile, weather: Weather) -> None:
    assert not differs(draw(make_tile, weather, panels=""), draw(make_tile, Weather()))


def test_imperial(make_tile: MakeTile, weather: Weather) -> None:
    assert differs(draw(make_tile, weather, metric=False), draw(make_tile, weather))


def test_themes(make_tile: MakeTile, weather: Weather) -> None:
    light = draw(make_tile, weather)
    for theme in (ThemeName.DARK, ThemeName.CLEAR):
        assert differs(draw(make_tile, weather, theme=theme), light)


def test_gaps_and_dry_humid_air(make_tile: MakeTile, forecast: dict[str, Any]) -> None:
    """Missing values break the lines; low humidity: its axis from 0; no rain,
    no snow, no night."""
    hourly = forecast["hourly"]
    count = len(hourly["time"])
    hourly["temperature_2m"] = [None if n % 5 == 0 else 3.0 for n in range(count)]
    hourly["dew_point_2m"] = [None] * count
    hourly["relative_humidity_2m"] = [30 + n % 20 for n in range(count)]
    hourly["precipitation"] = [0.0] * count
    hourly["is_day"] = [1] * count
    found = Weather.read(forecast, None)
    assert differs(draw(make_tile, found), draw(make_tile, Weather()))


def test_too_few_hours(make_tile: MakeTile, forecast: dict[str, Any]) -> None:
    found = forecast_of(forecast, 15)  # the sample from midnight: 14:00 is the last
    assert not differs(draw(make_tile, found), draw(make_tile, Weather()))
