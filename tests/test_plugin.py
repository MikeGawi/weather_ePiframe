import json
import logging
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
import requests_mock as requests_mocking
from PIL import ImageChops

from epiframe.config.property import ConfigError
from epiframe.plugins.base import PluginContext
from epiframe.plugins.network import DataCache, NetworkError
from epiframe.plugins.problems import ProblemStore
from epiframe.plugins.schedule import Schedule
from epiframe.plugins.testing import MakePlugin, MakeTile, check_plugin
from epiframe.tiles.model import TileSize
from weather_ePiframe import _plugin
from weather_ePiframe._plugin import AIR_FILE, FORECAST_FILE, KINDS, Plugin
from weather_ePiframe.drawing import KINDS as DRAWN
from weather_ePiframe.openmeteo import AIR_URL, FORECAST_URL

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 30, 14, 20).astimezone()


class GlobalConfig:
    def __init__(self) -> None:
        self.values = {
            "lat": "52.23",
            "lon": "21.01",
            "units": "metric",
            "language": "en",
        }

    def get(self, name: str) -> str:
        return self.values[name]

    def getint(self, name: str) -> int:
        return int(self.values[name])


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    folder = tmp_path / "weather_ePiframe"
    shutil.copytree(ROOT / "default", folder / "default")
    config = (ROOT / "default" / "config.default").read_text()
    (folder / "config.cfg").write_text(config.replace("is_enabled=0", "is_enabled=1"))
    return folder


def setting(folder: Path, name: str, value: str) -> None:
    config = folder / "config.cfg"
    lines = config.read_text().splitlines()
    changed = [
        f"{name}={value}" if line.startswith(f"{name}=") else line for line in lines
    ]
    config.write_text("\n".join(changed) + "\n")


@pytest.fixture
def now(monkeypatch: pytest.MonkeyPatch) -> list[datetime]:
    """The time of the plugin (change the item to move it)."""
    moment = [NOW]
    monkeypatch.setattr(_plugin, "_now", lambda: moment[0])
    return moment


@pytest.fixture
def global_values() -> GlobalConfig:
    return GlobalConfig()


@pytest.fixture
def plugin(folder: Path, now: list[datetime], global_values: GlobalConfig) -> Plugin:
    context = PluginContext(folder, logging.getLogger("test.weather"), global_values)
    return Plugin(context)


@pytest.fixture
def api(
    requests_mock: requests_mocking.Mocker,
    forecast: dict[str, Any],
    air: dict[str, Any],
) -> requests_mocking.Mocker:
    requests_mock.get(FORECAST_URL, json=forecast)
    requests_mock.get(AIR_URL, json=air)
    return requests_mock


def again(plugin: Plugin) -> Plugin:
    """The plugin with its changed settings."""
    return Plugin(plugin.context)


def test_plugin_checks(make_plugin: MakePlugin, make_tile: MakeTile) -> None:
    """The checks of ePiframe for every plugin: every kind, size and theme."""
    check_plugin(make_plugin(latitude="52.23", longitude="21.01"), make_tile)


def test_metadata(plugin: Plugin) -> None:
    assert plugin.requires == "2.7"
    hooks = ["schedule", "refresh", "tile_kinds", "draw_tile", "add_action"]
    assert all(plugin.implements(hook) for hook in hooks)
    assert not plugin.implements("postprocess_photo")


def test_kinds(plugin: Plugin) -> None:
    kinds = plugin.tile_kinds()
    assert [kind.key for kind in kinds] == [*DRAWN, "details", "chart"]
    assert all(TileSize.CELLS in kind.sizes for kind in kinds)
    assert kinds == list(KINDS)


def test_config_file_is_the_default() -> None:
    assert (ROOT / "config.cfg").read_text() == (
        ROOT / "default/config.default"
    ).read_text()


def test_settings_are_valid(plugin: Plugin) -> None:
    assert plugin.config.check() == []  # raises on an error


@pytest.mark.parametrize(
    ("name", "value"), [("latitude", "91"), ("refresh_minutes", "5")]
)
def test_wrong_settings(plugin: Plugin, folder: Path, name: str, value: str) -> None:
    setting(folder, name, value)
    with pytest.raises(ConfigError):
        again(plugin).config.check()


def test_place(plugin: Plugin, folder: Path, global_values: GlobalConfig) -> None:
    assert (plugin.place.latitude, plugin.place.longitude) == (52.23, 21.01)

    setting(folder, "latitude", "50.06")
    setting(folder, "longitude", "19.94")
    place = again(plugin).place
    assert (place.latitude, place.longitude) == (50.06, 19.94)

    global_values.values["lat"] = ""
    with pytest.raises(ValueError, match="No place"):
        _ = plugin.place


def test_units(plugin: Plugin, global_values: GlobalConfig) -> None:
    assert plugin.metric
    global_values.values["units"] = "imperial"
    assert not plugin.metric


def test_schedule(plugin: Plugin, folder: Path) -> None:
    assert plugin.schedule() == Schedule(every=timedelta(minutes=30), at=("0:00",))
    setting(folder, "refresh_minutes", "60")
    assert again(plugin).schedule() == Schedule(every=timedelta(hours=1), at=("0:00",))


def test_session(plugin: Plugin) -> None:
    assert plugin.session is plugin.session


def test_update(plugin: Plugin, api: requests_mocking.Mocker, folder: Path) -> None:
    plugin.update()

    forecast, air = api.request_history
    assert forecast.qs["latitude"] == ["52.23"]
    assert "temperature_unit" not in forecast.qs
    assert air.qs["forecast_days"] == ["4"]
    kept = DataCache(folder / FORECAST_FILE).read()
    assert kept is not None
    assert kept.data["current"]["temperature_2m"] == 5.6
    assert DataCache(folder / AIR_FILE).read() is not None


def test_update_imperial(
    plugin: Plugin, api: requests_mocking.Mocker, global_values: GlobalConfig
) -> None:
    global_values.values["units"] = "imperial"
    plugin.update()
    assert api.request_history[0].qs["temperature_unit"] == ["fahrenheit"]


def test_refresh(
    plugin: Plugin, api: requests_mocking.Mocker, forecast: dict[str, Any]
) -> None:
    assert plugin.refresh(MagicMock()) is True  # the first data
    api.get(FORECAST_URL, json=forecast | {"generationtime_ms": 7})
    assert plugin.refresh(MagicMock()) is False  # the same data

    forecast["current"]["temperature_2m"] = 7.1
    api.get(FORECAST_URL, json=forecast)
    assert plugin.refresh(MagicMock()) is True


def test_refresh_without_internet(
    plugin: Plugin,
    api: requests_mocking.Mocker,
    now: list[datetime],
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plugin.refresh(MagicMock())
    api.get(FORECAST_URL, status_code=503)

    # the kept data are drawn, the problem is reported
    assert plugin.refresh(MagicMock()) is False
    assert any("Can't read the weather" in message for message in caplog.messages)
    assert "503" in ProblemStore().problems()["weather_ePiframe"].problem
    fetched = DataCache(plugin.path / FORECAST_FILE).read()
    assert fetched is not None
    assert plugin._context(fetched.fetched + timedelta(minutes=60), "en").note is None

    # after two refreshes they are shown "as of"
    note = plugin._context(fetched.fetched + timedelta(minutes=61), "en").note
    assert note is not None
    assert note.startswith("as of")

    # read again: the problem ends
    api.get(FORECAST_URL, json={"current": {}})
    plugin.refresh(MagicMock())
    assert ProblemStore().problems() == {}


def test_first_refresh_without_internet(
    plugin: Plugin, requests_mock: requests_mocking.Mocker
) -> None:
    requests_mock.get(FORECAST_URL, status_code=500, text="down")
    assert plugin.refresh(MagicMock()) is False
    assert "500" in ProblemStore().problems()["weather_ePiframe"].problem


def test_refresh_without_place(plugin: Plugin, global_values: GlobalConfig) -> None:
    global_values.values["lon"] = ""
    assert plugin.refresh(MagicMock()) is False
    assert "No place" in ProblemStore().problems()["weather_ePiframe"].problem


def test_air_error_is_reported(plugin: Plugin, api: requests_mocking.Mocker) -> None:
    plugin.update()
    api.get(AIR_URL, status_code=429)
    with pytest.raises(NetworkError, match="429"):
        plugin.update()


# ---------------------------------------------------------------------- tiles


def test_draw_tile(
    plugin: Plugin,
    api: requests_mocking.Mocker,
    make_tile: MakeTile,
    now: list[datetime],
) -> None:
    empty = make_tile(TileSize.SMALL, kind="now")
    plugin.draw_tile(empty)
    plugin.update()
    now[0] = (
        datetime.now()
        .astimezone()
        .replace(year=2026, month=12, day=30, hour=14, minute=20)
    )
    tile = make_tile(TileSize.SMALL, kind="now")
    plugin.draw_tile(tile)
    assert ImageChops.difference(empty.image, tile.image).getbbox() is not None


def test_cache_files(
    plugin: Plugin, api: requests_mocking.Mocker, folder: Path
) -> None:
    plugin.update()
    content = json.loads((folder / AIR_FILE).read_text())
    assert content["data"]["current"]["european_aqi"] == 37


# --------------------------------------------------------------------- action


def test_action(plugin: Plugin, api: requests_mocking.Mocker, folder: Path) -> None:
    frame = MagicMock()
    [action] = plugin.add_action(frame)

    action.run()

    assert action.id == "weather"
    assert (folder / FORECAST_FILE).exists()
    frame.overlays.assert_called_once_with()


def test_action_error(plugin: Plugin, requests_mock: requests_mocking.Mocker) -> None:
    frame = MagicMock()
    requests_mock.get(FORECAST_URL, status_code=500)
    [action] = plugin.add_action(frame)

    with pytest.raises(NetworkError):
        action.run()

    frame.overlays.assert_not_called()


def test_sensors(plugin: Plugin, api: requests_mocking.Mocker) -> None:
    sensors = {sensor.key: sensor for sensor in plugin.sensors()}
    assert list(sensors) == ["european_aqi", "pm2_5", "pm10"]
    assert sensors["pm2_5"].name == "Outdoor PM2.5"
    assert sensors["pm2_5"].unit == "µg/m³"
    assert sensors["pm2_5"].device_class == "pm25"
    assert sensors["pm10"].device_class == "pm10"
    assert sensors["european_aqi"].device_class == "aqi"
    assert {sensor.state_class for sensor in sensors.values()} == {"measurement"}
    # nothing read yet
    assert [sensor.value() for sensor in sensors.values()] == [None, None, None]

    plugin.update()
    assert [sensor.value() for sensor in sensors.values()] == [37, 11.4, 14.5]


def test_sensors_of_old_air(
    plugin: Plugin, api: requests_mocking.Mocker, now: list[datetime]
) -> None:
    plugin.update()
    now[0] += timedelta(hours=3)  # the hour of the forecast of the air
    assert plugin.air_now("pm2_5") == 5 + 17 % 20
