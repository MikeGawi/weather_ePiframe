"""The tiles of the weather, drawn with ePiframe's drawing kit.

Every kind lays its content out by the room it got (``tile.cells``, the pixels),
not by the name of the size: a wide tile puts things side by side, a tall one
one below the other.

- ``now``: the icon and the temperature; with room: feels like, humidity, wind;
- ``today``: the day's icon, the highest and the lowest temperature, the chance
  of rain, sunrise and sunset;
- ``days`` and ``hours``: as many days (hours) as fit, side by side in a wide
  tile, one below the other in a tall one;
- ``meteogram``: the chosen series of the next hours, each in a band of its own;
- ``air``: the European air index and its level, PM2.5 and PM10;
- ``pollen``: the plants that flower now, with their levels;
- ``uv``: the UV index now and today's highest.

Old data (the internet was down) get "as of 15 Dec 18:00" at the bottom.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from epiframe import fonts
from epiframe.tiles import names
from epiframe.tiles.model import Tile, TileSize
from epiframe.tiles.paint import MIN_TEXT, Box, Painter
from epiframe.tiles.theme import Ink
from epiframe.weather.stamp import ICONS, round_half_up

from .levels import (
    HIGH_POLLEN,
    HIGH_UV,
    NO_POLLEN,
    POOR,
    Phrases,
    air_level,
    pollen_level,
    uv_level,
)
from .openmeteo import POLLEN, Weather

TEXT = 0.14  # the text size, of a cell
MIN_SIZE = 16  # px: smaller is hard to read across a room
STALE = timedelta(hours=2)  # "current" older than this: the hour from the forecast
SLOT = 0.75  # the narrowest day or hour side by side, of a cell
ROW = 0.42  # the lowest day or hour one below the other, of a cell
WIDE = 1.6  # width / height from which a tile is laid out side by side
SUNRISE, SUNSET, UMBRELLA, WIND, HUMIDITY = (
    "\uf051",
    "\uf052",
    "\uf084",
    "\uf050",
    "\uf07a",
)
KINDS = ("now", "today", "days", "hours", "meteogram", "air", "pollen", "uv")
DEGREES = "°"
DASH = "\u2013"  # no value, a range

# WMO weather codes of Open-Meteo -> the icons of OpenWeather of ePiframe
CODES = {
    0: "01",
    1: "02",
    2: "03",
    3: "04",
    45: "50",
    48: "50",
    **dict.fromkeys((51, 53, 55, 56, 57, 80, 81, 82), "09"),
    **dict.fromkeys((61, 63, 65, 66, 67), "10"),
    **dict.fromkeys((71, 73, 75, 77, 85, 86), "13"),
    **dict.fromkeys((95, 96, 99), "11"),
}


def glyph(code: float | None, day: bool = True) -> str:
    """The icon of a WMO weather ``code`` (none for an unknown one)."""
    base = CODES.get(int(code)) if code is not None else None
    if base is None:
        return ""
    if base == "09" and not day:  # ePiframe's 09n is a plain cloud
        base = "10"
    return ICONS[f"{base}{'d' if day else 'n'}"]


def degrees(value: float | None) -> str:
    """``21°`` (a dash without a value)."""
    return DASH if value is None else f"{round_half_up(value)}{DEGREES}"


def number(value: float | None, unit: str = "") -> str:
    return DASH if value is None else f"{round_half_up(value)}{unit}"


@dataclass(frozen=True)
class Series:
    """A series of the meteogram: a column of the hourly forecast (or of the
    air: ``air``), drawn as a line or as bars."""

    key: str
    column: str
    bars: bool = False
    air: bool = False


SERIES = (
    Series("temperature", "temperature_2m"),
    Series("feels", "apparent_temperature"),
    Series("precipitation", "precipitation", bars=True),
    Series("probability", "precipitation_probability", bars=True),
    Series("humidity", "relative_humidity_2m"),
    Series("wind", "wind_speed_10m"),
    Series("pressure", "pressure_msl"),
    Series("clouds", "cloud_cover", bars=True),
    Series("uv", "uv_index"),
    Series("air", "european_aqi", air=True),
    Series("pm2_5", "pm2_5", air=True),
    Series("pm10", "pm10", air=True),
)
SERIES_KEYS = tuple(one.key for one in SERIES)
PLANTS = tuple(plant.removesuffix("_pollen") for plant in POLLEN)


@dataclass(frozen=True)
class Context:
    """What all the tiles of one drawing share."""

    weather: Weather
    now: datetime
    metric: bool
    phrases: Phrases
    note: str | None = None  # "as of ..." of old data


def cell_of(tile: Tile) -> int:
    """The side of one cell of the grid in the tile (pixels)."""
    if tile.size is TileSize.STRIP:
        return min(tile.width, tile.height)
    columns, rows = tile.cells
    return min(tile.width // columns, tile.height // rows)


def now_values(weather: Weather, now: datetime) -> Mapping[str, float] | None:
    """The weather now: ``current``, or the hour of the forecast when it is old."""
    current = weather.current
    if current.time is not None and abs(now - current.time) <= STALE:
        return current.values
    return _hour(weather, now)


def _hour(weather: Weather, now: datetime) -> Mapping[str, float] | None:
    hourly = weather.hourly
    index = hourly.hour_at(now)
    if index is None:
        return None
    values = {name: hourly.number(name, index) for name in hourly.columns}
    return {name: value for name, value in values.items() if value is not None}


def air_values(weather: Weather, now: datetime) -> Mapping[str, float] | None:
    """The air now: ``current`` of the air, or its hour when it is old."""
    current = weather.air_now
    if current.time is not None and abs(now - current.time) <= STALE:
        return current.values
    air = weather.air
    index = air.hour_at(now)
    if index is None:
        return None
    values = {name: air.number(name, index) for name in air.columns}
    return {name: value for name, value in values.items() if value is not None}


def split(box: Box, part: float, *, across: bool) -> tuple[Box, Box]:
    """``box`` cut in two: ``part`` of its width (``across``) or of its height."""
    left, top, right, bottom = box
    if across:
        middle = left + round((right - left) * part)
        return (left, top, middle, bottom), (middle, top, right, bottom)
    middle = top + round((bottom - top) * part)
    return (left, top, right, middle), (left, middle, right, bottom)


def slots(box: Box, count: int, *, across: bool) -> list[Box]:
    """``box`` cut into ``count`` equal parts side by side (``across``) or one
    below the other."""
    left, top, right, bottom = box
    size = ((right - left) if across else (bottom - top)) / max(count, 1)
    if across:
        return [
            (left + round(i * size), top, left + round((i + 1) * size), bottom)
            for i in range(count)
        ]
    return [
        (left, top + round(i * size), right, top + round((i + 1) * size))
        for i in range(count)
    ]


def width(box: Box) -> int:
    return box[2] - box[0]


def height(box: Box) -> int:
    return box[3] - box[1]


@dataclass(frozen=True)
class Entry:
    """A day or an hour: its label, icon and text."""

    label: str
    icon: str
    text: str


class WeatherPainter:
    """Draws one tile of a kind (of :data:`kinds`: a method ``_<kind>``)."""

    kinds: tuple[str, ...] = KINDS

    def __init__(self, tile: Tile, context: Context) -> None:
        self.tile = tile
        self.context = context
        self.paint = Painter(tile)
        self.cell = cell_of(tile)
        self.size = max(MIN_SIZE, MIN_TEXT, round(self.cell * TEXT))

    @property
    def phrases(self) -> Phrases:
        return self.context.phrases

    def draw(self, kind: str) -> None:
        """Draw the tile of ``kind`` (with its settings in ``tile.settings``)."""
        self.paint.card()
        box = self._note(self.paint.inner)
        known = kind in self.kinds
        draw: Callable[[Box], None] = (
            getattr(self, f"_{kind}") if known else self._no_data
        )
        draw(box)

    def _note(self, box: Box) -> Box:
        """Draw "as of ..." at the bottom of ``box``; return the rest."""
        note = self.context.note
        if not note:
            return box
        left, top, right, bottom = box
        size = max(MIN_TEXT, round(self.size * 0.8))
        self.paint.text((left, bottom), note, size, ink=Ink.MUTED, anchor="ld")
        return left, top, right, bottom - round(size * 1.3)

    def _no_data(self, box: Box) -> None:
        self.paint.fit(box, self.phrases.no_data, ink=Ink.MUTED, largest=self.size)

    @property
    def _across(self) -> bool:
        return self.tile.width >= WIDE * self.tile.height

    def _icon(self, box: Box, icon: str, part: float = 0.8) -> None:
        if icon:
            middle = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
            side = round(min(width(box), height(box)) * part)
            self.paint.icon(middle, icon, side)

    def _items(self, box: Box, items: Sequence[tuple[str, str]]) -> None:
        """Small icons with their texts side by side (as many as fit)."""
        fitting = [item for item in items if item[1]]
        size = min(self.size, round(height(box) * 0.7))
        for part, (icon, text) in zip(
            slots(box, len(fitting), across=True), fitting, strict=False
        ):
            mark, rest = split(part, 0.3, across=True)
            self._icon(mark, icon, 0.9)
            self.paint.fit(rest, text, largest=size, center=False)

    # ----------------------------------------------------------------- now

    def _now(self, box: Box) -> None:
        values = now_values(self.context.weather, self.context.now)
        if not values:
            self._no_data(box)
            return
        main, details = self._main_and_details(box)
        icon = glyph(values.get("weather_code"), values.get("is_day", 1) > 0)
        self._icon_and_text(main, icon, degrees(values.get("temperature_2m")))
        if details is not None:
            self._now_details(details, values)

    def _main_and_details(self, box: Box) -> tuple[Box, Box | None]:
        """The room of the main values and of the details (``None``: none)."""
        if height(box) >= 1.5 * self.cell:
            return split(box, 0.65, across=False)
        if width(box) >= 3 * self.cell:
            return split(box, 0.6, across=True)
        return box, None

    def _icon_and_text(self, box: Box, icon: str, text: str) -> None:
        across = width(box) >= WIDE * height(box) or not icon
        first, second = split(box, 0.45 if icon else 0, across=across)
        self._icon(first, icon)
        self.paint.fit(second, text, bold=True)

    def _now_details(self, box: Box, values: Mapping[str, float]) -> None:
        metric = self.context.metric
        feels = self.phrases.feels.format(
            value=degrees(values.get("apparent_temperature"))
        )
        wind = number(values.get("wind_speed_10m"), " km/h" if metric else " mph")
        humidity = number(values.get("relative_humidity_2m"), "%")
        rows = slots(box, 2, across=False)
        self.paint.fit(rows[0], feels, ink=Ink.MUTED, largest=self.size)
        self._items(rows[1], [(HUMIDITY, humidity), (WIND, wind)])

    # --------------------------------------------------------------- today

    def _today(self, box: Box) -> None:
        daily = self.context.weather.daily
        today = self.context.now.date()
        index = daily.day_of(today)
        if index is None:
            self._no_data(box)
            return
        language = self.tile.language
        label = names.day_label(today, today, language).capitalize()
        header, rest = split(box, 0.22, across=False)
        self.paint.fit(header, label, bold=True, ink=Ink.ACCENT, largest=self.size)
        main, details = split(rest, 0.65, across=False)
        high = daily.number("temperature_2m_max", index)
        low = daily.number("temperature_2m_min", index)
        icon = glyph(daily.number("weather_code", index))
        self._icon_and_text(main, icon, f"{degrees(high)} / {degrees(low)}")
        self._items(details, self._today_items(index))

    def _today_items(self, index: int) -> list[tuple[str, str]]:
        daily = self.context.weather.daily
        rise, set_ = daily.moment("sunrise", index), daily.moment("sunset", index)
        chance = daily.number("precipitation_probability_max", index)
        items = [(UMBRELLA, number(chance, "%") if chance is not None else "")]
        if width(self.paint.inner) >= 2 * self.cell:
            items += [
                (SUNRISE, names.time_text(rise) if rise else ""),
                (SUNSET, names.time_text(set_) if set_ else ""),
            ]
        return items

    # ------------------------------------------------------- days and hours

    def _days(self, box: Box) -> None:
        self._entries(box, self._day_entries())

    def _day_entries(self) -> list[Entry]:
        daily = self.context.weather.daily
        today = self.context.now.date()
        start = daily.day_of(today)
        if start is None:
            return []
        language = self.tile.language
        return [
            Entry(
                names.day_label(daily.times[i].date(), today, language, short=True),
                glyph(daily.number("weather_code", i)),
                f"{degrees(daily.number('temperature_2m_max', i))} "
                f"{degrees(daily.number('temperature_2m_min', i))}",
            )
            for i in range(start, len(daily.times))
        ]

    def _hours(self, box: Box) -> None:
        self._entries(box, self._hour_entries())

    def _hour_entries(self) -> list[Entry]:
        hourly = self.context.weather.hourly
        start = hourly.hour_at(self.context.now)
        if start is None:
            return []
        step = int(self.tile.settings.get("step", "1"))
        return [
            Entry(
                names.time_text(hourly.times[i]),
                glyph(
                    hourly.number("weather_code", i),
                    (hourly.number("is_day", i) or 0) > 0,
                ),
                degrees(hourly.number("temperature_2m", i)),
            )
            for i in range(start, len(hourly.times), step)
        ]

    def _entries(self, box: Box, entries: list[Entry]) -> None:
        if not entries:
            self._no_data(box)
            return
        across = self._across or self.tile.height <= self.cell * 1.2
        count = min(len(entries), self._fitting(box, across=across))
        parts = slots(box, count, across=across)
        shown = entries[:count]
        room = split(parts[0], 0.25 if across else 0.4, across=not across)[0]
        size = self._label_size([entry.label for entry in shown], room)
        for part, entry in zip(parts, shown, strict=True):
            self._entry(part, entry, size, across=across)

    def _label_size(self, labels: Sequence[str], box: Box) -> int:
        """One size of the labels of the days (hours): the longest fits."""
        size = min(self.size, round(height(box) * 0.8))
        longest = max(labels, key=lambda label: fonts.text_font(size).getlength(label))
        while size > MIN_TEXT and fonts.text_font(size).getlength(longest) > width(box):
            size -= 1
        return size

    def _fitting(self, box: Box, *, across: bool) -> int:
        """How many days or hours fit (the setting ``count``: at most so many)."""
        room = (
            width(box) / (self.cell * SLOT)
            if across
            else height(box) / (self.cell * ROW)
        )
        wanted = self.tile.settings.get("count", "auto")
        fitting = max(1, int(room))
        return fitting if wanted == "auto" else min(fitting, int(wanted))

    def _entry(self, box: Box, entry: Entry, size: int, *, across: bool) -> None:
        if across:
            label, rest = split(box, 0.25, across=False)
            icon, text = split(rest, 0.6, across=False)
        else:
            label, rest = split(box, 0.4, across=True)
            icon, text = split(rest, 0.35, across=True)
        self.paint.fit(label, entry.label, ink=Ink.MUTED, largest=size)
        self._icon(icon, entry.icon)
        self.paint.fit(text, entry.text, bold=True, largest=round(self.size * 1.3))

    # ------------------------------------------------------------ meteogram

    def _meteogram(self, box: Box) -> None:
        chosen = self._series()
        times = self._window()
        if not (chosen and len(times) > 1):
            self._no_data(box)
            return
        plots, axis = split(
            box, 1 - min(0.18, self.size * 1.3 / height(box)), across=False
        )
        for band, series in zip(
            slots(plots, len(chosen), across=False), chosen, strict=True
        ):
            self._band(band, series, times)
        self._axis(axis, times)

    def _series(self) -> list[Series]:
        keys = self.tile.settings.get("series", "temperature").split(",")
        return [one for one in SERIES if one.key in keys]

    def _window(self) -> list[int]:
        """The hours of the meteogram: indexes of the forecast from now on."""
        hourly = self.context.weather.hourly
        start = hourly.hour_at(self.context.now)
        if start is None:
            return []
        hours = int(self.tile.settings.get("hours", "48"))
        return list(range(start, min(start + hours + 1, len(hourly.times))))

    def _values(self, series: Series, times: list[int]) -> list[float | None]:
        weather = self.context.weather
        hourly = weather.hourly
        if not series.air:
            return [hourly.number(series.column, i) for i in times]
        indexes = [weather.air.hour_at(hourly.times[i]) for i in times]
        return [
            weather.air.number(series.column, i) if i is not None else None
            for i in indexes
        ]

    def _band(self, box: Box, series: Series, times: list[int]) -> None:
        values = self._values(series, times)
        known = [value for value in values if value is not None]
        title, plot = split(box, min(0.4, self.size * 1.2 / height(box)), across=False)
        label = self.phrases.series[SERIES_KEYS.index(series.key)]
        if known:
            label += f"  {number(min(known))}{DASH}{number(max(known))}"
        self.paint.fit(title, label, ink=Ink.MUTED, largest=self.size, center=False)
        if known:
            self._plot(plot, values, series.bars)

    def _plot(self, box: Box, values: list[float | None], bars: bool) -> None:
        low, high = (
            min(v for v in values if v is not None),
            max(v for v in values if v is not None),
        )
        low = 0 if bars else low
        span = (high - low) or 1
        left, top, right, bottom = box
        step = (right - left) / (len(values) - 1)
        points = [
            (left + i * step, bottom - (value - low) / span * (bottom - top))
            for i, value in enumerate(values)
            if value is not None
        ]
        line = max(2, self.cell // 60)
        draw, theme = self.paint.draw, self.paint.theme
        if bars:
            for x, y in points:
                if y >= bottom:  # nothing: no bar
                    continue
                draw.line(
                    (x, bottom, x, y), theme.ink(Ink.ACCENT), max(1, round(step * 0.7))
                )
            return
        draw.line(points, theme.ink(Ink.TEXT), line, joint="curve")

    def _axis(self, box: Box, times: list[int]) -> None:
        """The hours under the meteogram, the short name of the day at
        midnight (only the days in a long one)."""
        hourly = self.context.weather.hourly
        left, top, right, bottom = box
        step = (right - left) / (len(times) - 1)
        every = 6 if len(times) <= 25 else 12 if len(times) <= 49 else 24
        size = min(self.size, height(box))
        for number_, index in enumerate(times):
            time = hourly.times[index]
            x = left + number_ * step
            if time.hour % every == 0 and 0 < number_ < len(times) - 1:
                label = self._axis_label(time)
                ink = Ink.TEXT if time.hour == 0 else Ink.MUTED
                self.paint.text(
                    (x, (top + bottom) / 2), label, size, ink=ink, anchor="mm"
                )

    def _axis_label(self, time: datetime) -> str:
        if time.hour == 0:
            return names.day_name(time.date(), self.tile.language, short=True)
        return f"{time.hour}"

    # ------------------------------------------------------------------ air

    def _air(self, box: Box) -> None:
        values = air_values(self.context.weather, self.context.now)
        index = values.get("european_aqi") if values else None
        if values is None or index is None:
            self._no_data(box)
            return
        level = air_level(index)
        main, details = self._main_and_details(box)
        self._value_and_level(
            main, number(index), self.phrases.air[level], level >= POOR
        )
        if details is not None:
            unit = " µg/m³"
            rows = slots(details, 2, across=False)
            self.paint.fit(
                rows[0], f"PM2.5 {number(values.get('pm2_5'), unit)}", largest=self.size
            )
            self.paint.fit(
                rows[1], f"PM10 {number(values.get('pm10'), unit)}", largest=self.size
            )

    def _value_and_level(self, box: Box, value: str, level: str, high: bool) -> None:
        """A big value with the name of its level under it (marked when high)."""
        top, bottom = split(box, 0.62, across=False)
        self.paint.fit(top, value, bold=True)
        size = min(self.size, round(height(bottom) * 0.6))
        middle = ((bottom[0] + bottom[2]) / 2, (bottom[1] + bottom[3]) / 2)
        if high:
            self.paint.badge(middle, level, size, anchor="mm")
        else:
            self.paint.text(middle, level, size, ink=Ink.MUTED, anchor="mm")

    # --------------------------------------------------------------- pollen

    def _pollen(self, box: Box) -> None:
        found = self._flowering()
        if found is None:
            self._no_data(box)
            return
        if not found:
            self.paint.fit(
                box, self.phrases.no_pollen, ink=Ink.MUTED, largest=self.size
            )
            return
        rows = max(1, int(height(box) / (self.size * 1.5)))
        for part, (plant, level) in zip(
            slots(box, min(rows, len(found)), across=False), found, strict=False
        ):
            name, value = split(part, 0.5, across=True)
            plants = self.phrases.plants
            self.paint.fit(
                name, plants[PLANTS.index(plant)], largest=self.size, center=False
            )
            ink = Ink.ACCENT if level >= HIGH_POLLEN else Ink.TEXT
            self.paint.fit(
                value,
                self.phrases.pollen[level],
                ink=ink,
                largest=self.size,
                center=False,
            )

    def _flowering(self) -> list[tuple[str, int]] | None:
        """The chosen plants with pollen now, the highest level first (``None``:
        no data of the air)."""
        air = self.context.weather.air
        index = air.hour_at(self.context.now)
        if index is None:
            return None
        chosen = self.tile.settings.get("plants", ",".join(PLANTS)).split(",")
        found = []
        for plant in PLANTS:
            grains = air.number(f"{plant}_pollen", index)
            if plant in chosen and grains is not None and grains >= NO_POLLEN:
                found.append((plant, pollen_level(f"{plant}_pollen", grains)))
        return sorted(found, key=lambda item: -item[1])

    # ------------------------------------------------------------------- uv

    def _uv(self, box: Box) -> None:
        values = now_values(self.context.weather, self.context.now)
        index = values.get("uv_index") if values else None
        if index is None:
            self._no_data(box)
            return
        level = uv_level(index)
        main, details = self._main_and_details(box)
        text = f"UV {number(index)}"
        self._value_and_level(main, text, self.phrases.uv[level], level >= HIGH_UV)
        daily = self.context.weather.daily
        day = daily.day_of(self.context.now.date())
        highest = daily.number("uv_index_max", day) if day is not None else None
        if details is not None and highest is not None:
            self.paint.fit(
                details, f"max {number(highest)}", ink=Ink.MUTED, largest=self.size
            )
