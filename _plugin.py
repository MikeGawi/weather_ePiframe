"""Weather_ePiframe: the weather, the air and the pollen of Open-Meteo in
ePiframe tiles (ePiframe 2.7+).

The forecast (16 days, hour by hour) and the air quality with the pollen
(4 days) of the place (``latitude``, ``longitude``; empty: ``lat`` and ``lon`` of
ePiframe's weather) are read every ``refresh_minutes`` and at midnight (the
service, :meth:`Plugin.refresh`), kept in ``forecast.json`` and ``air.json`` and
drawn in the tiles placed on the *Tiles* page: one kind of tile for each view
(:meth:`Plugin.tile_kinds`), some with settings of their own (how many days,
the series of the meteogram). Without the internet the kept data are drawn,
with "as of" once they are older than two refreshes, and the problem is
reported to ePiframe. The air now (European AQI, PM2.5, PM10) is also in sensors
of the frame in Home Assistant (:meth:`Plugin.sensors`, ePiframe 2.7 with
``use_mqtt``).
"""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from epiframe.config.property import ConfigProperty, PropertyType
from epiframe.plugins.base import Plugin as PluginBase
from epiframe.plugins.network import (
    DataCache,
    NetworkError,
    fetch_json,
    new_session,
)
from epiframe.plugins.schedule import Schedule
from epiframe.tiles.model import Tile, TileKind, TileOption, TileSize
from epiframe.tiles.names import as_of_text
from epiframe.web.extensions import Action

from .chart import PANELS, ChartPainter
from .details import DetailsPainter
from .drawing import PLANTS, SERIES_KEYS, Context, WeatherPainter, air_values
from .levels import phrases
from .openmeteo import Place, Weather, air_request, forecast_request, same

if TYPE_CHECKING:
    import requests

    from epiframe.plugins.sensors import Sensor
    from epiframe.service.frame import Frame

FORECAST_FILE = "forecast.json"
AIR_FILE = "air.json"
MIDNIGHT = "0:00"  # "today" moves
SHORTEST = 10  # refresh_minutes: Open-Meteo has new values every 15 minutes
ALL = (TileSize.SMALL, TileSize.WIDE, TileSize.LARGE, TileSize.STRIP, TileSize.CELLS)
DENSITY = "µg/m³"  # of the PM sensors
COUNTS = ("auto", *(str(number) for number in range(1, 17)))


def _now() -> datetime:
    return datetime.now().astimezone()


KINDS = (
    TileKind("now", "Weather now", ALL),
    TileKind("today", "Weather today", ALL),
    TileKind(
        "days",
        "Next days",
        ALL,
        (
            TileOption(
                "count",
                "Days",
                "auto",
                COUNTS,
                help="auto: as many as fit",
            ),
        ),
    ),
    TileKind(
        "hours",
        "Next hours",
        ALL,
        (
            TileOption("count", "Hours", "auto", COUNTS, help="auto: as many as fit"),
            TileOption("step", "Every", "1", ("1", "2", "3", "6"), help="hours"),
        ),
    ),
    TileKind(
        "meteogram",
        "Meteogram",
        ALL,
        (
            TileOption(
                "series",
                "Series",
                "temperature,precipitation",
                SERIES_KEYS,
                multiple=True,
                help="each in a band of its own",
            ),
            TileOption("hours", "Hours", "48", ("12", "24", "48", "72", "96", "168")),
        ),
    ),
    TileKind("air", "Air quality", ALL),
    TileKind(
        "pollen",
        "Pollen",
        ALL,
        (
            TileOption(
                "plants",
                "Plants",
                ",".join(PLANTS),
                PLANTS,
                multiple=True,
                help="Europe only, in their season",
            ),
        ),
    ),
    TileKind("uv", "UV index", ALL),
    TileKind("details", "Weather details", ALL),
    TileKind(
        "chart",
        "Meteogram with axes",
        ALL,
        (
            TileOption(
                "panels",
                "Panels",
                ",".join(PANELS[:3]),
                PANELS,
                multiple=True,
                help="temperature with the dew point, precipitation with the "
                "humidity, pressure, wind with the gusts",
            ),
            TileOption("hours", "Hours", "72", ("24", "48", "72", "96", "120", "168")),
        ),
    ),
)


PAINTERS: dict[str, type[WeatherPainter]] = {
    "details": DetailsPainter,
    "chart": ChartPainter,
}


class Plugin(PluginBase):
    name = "Weather"
    author = "MikeGawi"
    description = "The weather, the air and the pollen of Open-Meteo in tiles"
    site = "https://github.com/MikeGawi/weather_ePiframe"
    info = "Open-Meteo (no key, CC BY 4.0; the air: Copernicus CAMS), LGPL-2.1"
    requires = "2.7"  # kinds of tile
    _session: "requests.Session | None" = None

    def settings(self) -> list[ConfigProperty]:
        return [
            *super().settings(),  # is_enabled
            ConfigProperty(
                "latitude",
                PropertyType.FLOAT,
                not_empty=False,
                min_value=-90,
                max_value=90,
            ),
            ConfigProperty(
                "longitude",
                PropertyType.FLOAT,
                not_empty=False,
                min_value=-180,
                max_value=180,
            ),
            ConfigProperty("refresh_minutes", PropertyType.INTEGER, min_value=SHORTEST),
        ]

    # ------------------------------------------------------------------ data

    @property
    def session(self) -> "requests.Session":
        if self._session is None:
            self._session = new_session()
        return self._session

    @property
    def place(self) -> Place:
        """The place of the plugin, else the one of ePiframe's weather; raise
        ``ValueError`` without any."""
        latitude = self.config.get("latitude") or self.global_config.get("lat")
        longitude = self.config.get("longitude") or self.global_config.get("lon")
        if not (latitude and longitude):
            raise ValueError("No place: set latitude and longitude")
        return Place(float(latitude), float(longitude))

    @property
    def metric(self) -> bool:
        return self.global_config.get("units") != "imperial"

    @property
    def refresh_minutes(self) -> int:
        return self.config.getint("refresh_minutes")

    def _cache(self, name: str) -> DataCache:
        return DataCache(self.path / name)

    def schedule(self) -> Schedule | None:
        every = timedelta(minutes=self.refresh_minutes)
        return Schedule(every=every, at=(MIDNIGHT,))

    def refresh(self, frame: "Frame") -> bool:
        """Read the weather; return whether it changed (also: a new day, a new
        hour of the hours tile)."""
        before = self._kept()
        self._read()
        return not same(before, self._kept())

    def _kept(self) -> tuple[object, object]:
        forecast, air = (self._cache(name).read() for name in (FORECAST_FILE, AIR_FILE))
        return (
            forecast.data if forecast else None,
            air.data if air else None,
        )

    def _read(self) -> None:
        """Read the weather; an error is logged and reported."""
        try:
            self.update()
        except (NetworkError, ValueError) as error:
            self.logger.error(f"Can't read the weather: {error}")
            self.report_problem(f"Can't read the weather: {error}")

    def update(self) -> None:
        """Read the forecast and the air of the place and keep them; raise
        ``NetworkError`` (nothing of it kept) or ``ValueError`` (no place). A
        failed reading with kept data is reported, the kept data stay."""
        place = self.place
        forecast = fetch_json(
            self.session,
            forecast_request(place, self.metric),
            self._cache(FORECAST_FILE),
        )
        air = fetch_json(self.session, air_request(place), self._cache(AIR_FILE))
        error = forecast.error or air.error
        if error is not None:
            raise error
        self.report_success()

    def _weather(self) -> Weather:
        forecast, air = self._kept()
        return Weather.read(forecast, air)

    def _context(self, now: datetime, language: str) -> Context:
        forecast = self._cache(FORECAST_FILE).read()
        fetched = forecast.fetched if forecast else None
        return Context(
            self._weather(),
            now,
            self.metric,
            phrases(language),
            self._note(fetched, now),
        )

    def _note(self, fetched: datetime | None, now: datetime) -> str | None:
        """ "as of ..." when the data are older than two refreshes."""
        if fetched is None or now - fetched <= timedelta(
            minutes=2 * self.refresh_minutes
        ):
            return None
        return as_of_text(fetched.astimezone(), self.global_config.get("language"))

    # ------------------------------------------------------------------ tiles

    def tile_kinds(self) -> list[TileKind]:
        return list(KINDS)

    def draw_tile(self, tile: Tile) -> None:
        context = self._context(_now(), tile.language)
        painter = PAINTERS.get(tile.kind, WeatherPainter)
        painter(tile, context).draw(tile.kind)

    # ----------------------------------------------------------------- action

    def add_action(self, frame: "Frame") -> list[Action]:
        def read_now() -> None:
            self.update()  # an error is the answer
            frame.overlays()

        return [
            Action(
                "weather",
                "Refresh Weather",
                read_now,
                "bi bi-cloud-sun",
                description="Read the weather again and show it",
            )
        ]

    # ---------------------------------------------------------- Home Assistant

    def air_now(self, name: str) -> float | None:
        """The value ``name`` of the air now (``None``: no data for now)."""
        values = air_values(self._weather(), _now())
        return values.get(name) if values else None

    def sensors(self) -> list["Sensor"]:
        # imported here: ePiframe 2.7.0a1 has no sensors and still loads the plugin
        from epiframe.plugins.sensors import Sensor  # noqa: PLC0415

        def reader(name: str) -> Callable[[], float | None]:
            return lambda: self.air_now(name)

        return [
            Sensor(
                "european_aqi",
                "Outdoor air quality (European AQI)",
                reader("european_aqi"),
                device_class="aqi",
                state_class="measurement",
            ),
            *(
                Sensor(
                    key,
                    f"Outdoor {name}",
                    reader(key),
                    unit=DENSITY,
                    device_class=key.replace("_", ""),
                    state_class="measurement",
                )
                for key, name in (("pm2_5", "PM2.5"), ("pm10", "PM10"))
            ),
        ]
