import pytest

from weather_ePiframe.drawing import SERIES
from weather_ePiframe.levels import (
    PHRASES,
    POLLEN_LIMITS,
    air_level,
    phrases,
    pollen_level,
    uv_level,
)
from weather_ePiframe.openmeteo import POLLEN


@pytest.mark.parametrize(
    ("index", "level"),
    [
        (0, 0),
        (19.9, 0),
        (20, 1),
        (39, 1),
        (40, 2),
        (60, 3),
        (80, 4),
        (100, 5),
        (300, 5),
    ],
)
def test_air_level(index: float, level: int) -> None:
    assert air_level(index) == level


@pytest.mark.parametrize(
    ("index", "level"),
    [(0, 0), (2.4, 0), (2.5, 1), (5, 1), (6, 2), (7.6, 3), (10, 3), (11, 4), (14, 4)],
)
def test_uv_level(index: float, level: int) -> None:
    assert uv_level(index) == level


@pytest.mark.parametrize(
    ("plant", "grains", "level"),
    [
        ("birch_pollen", 5, 0),
        ("birch_pollen", 10, 1),
        ("birch_pollen", 499, 2),
        ("birch_pollen", 2000, 3),
        ("ragweed_pollen", 5, 1),
        ("ragweed_pollen", 30, 3),
    ],
)
def test_pollen_level(plant: str, grains: float, level: int) -> None:
    assert pollen_level(plant, grains) == level


def test_every_plant_has_limits() -> None:
    assert set(POLLEN_LIMITS) == set(POLLEN)


@pytest.mark.parametrize("code", sorted(PHRASES))
def test_phrases_complete(code: str) -> None:
    found = PHRASES[code]
    assert len(found.air) == 6
    assert len(found.uv) == 5
    assert len(found.pollen) == 4
    assert len(found.plants) == len(POLLEN)
    assert len(found.series) == len(SERIES)
    assert "{value}" in found.feels
    assert all(found.air + found.uv + found.pollen + found.plants + found.series)


def test_phrases_of_other_languages() -> None:
    assert phrases("pl").no_pollen == "Brak pyłków"
    assert phrases("xx") == PHRASES["en"]
