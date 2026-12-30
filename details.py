"""The ``details`` tile: a big icon and, beside it (below it in a narrow tile),
the weather in words, the temperature with one decimal and the humidity, the
pressure, sunrise and sunset. What doesn't fit goes: first the sun, then the
pressure, then the words."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from epiframe import fonts
from epiframe.tiles import names
from epiframe.tiles.paint import MIN_TEXT, Box

from .conditions import condition
from .drawing import (
    DASH,
    DEGREES,
    SUNRISE,
    SUNSET,
    WeatherPainter,
    glyph,
    height,
    now_values,
    split,
    width,
)

THERMOMETER, DROP, BAROMETER = "\uf055", "\uf078", "\uf079"
ACROSS = 1.4  # width / height from which the icon is beside the texts
MAIN = 1.5  # the size of the temperature line, of the text size
LINE = 1.35  # the height of a line, of its size
GAP = 0.35  # between the parts of a line, of its size
INCHES_OF_MERCURY = 0.02953  # in a hPa


@dataclass(frozen=True)
class Part:
    """A piece of a line: a Weather Icons glyph or a text."""

    text: str
    icon: bool = False


@dataclass(frozen=True)
class Line:
    parts: tuple[Part, ...]
    main: bool = False  # the temperature line: bigger, bold


def decimal_degrees(value: float | None, metric: bool) -> str:
    """``4.0°C`` (``-0.0`` is ``0.0``)."""
    if value is None:
        return DASH
    return f"{round(value, 1) + 0.0:.1f}{DEGREES}{'C' if metric else 'F'}"


def pressure_text(value: float | None, metric: bool) -> str:
    """``1019 hPa``, imperial ``30.09 inHg``."""
    if value is None:
        return DASH
    if metric:
        return f"{round(value)} hPa"
    return f"{value * INCHES_OF_MERCURY:.2f} inHg"


class DetailsPainter(WeatherPainter):
    kinds = (*WeatherPainter.kinds, "details")

    def _details(self, box: Box) -> None:
        values = now_values(self.context.weather, self.context.now)
        if not values:
            self._no_data(box)
            return
        icon = glyph(values.get("weather_code"), values.get("is_day", 1) > 0)
        across = width(box) >= ACROSS * height(box)
        part = (
            min(height(box), round(width(box) * 0.4)) / width(box) if across else 0.45
        )
        icon_box, texts = split(box, part, across=across)
        self._icon(icon_box, icon, 0.9)
        self._lines(texts, self._detail_lines(values))

    def _detail_lines(self, values: Mapping[str, float]) -> list[Line]:
        """The lines from the most needed: the temperature, the words, the
        pressure, the sun (the order on the tile: words first)."""
        metric = self.context.metric
        temperature = decimal_degrees(values.get("temperature_2m"), metric)
        humidity = values.get("relative_humidity_2m")
        main = [Part(THERMOMETER, icon=True), Part(temperature)]
        if humidity is not None:
            main += [Part("/"), Part(DROP, icon=True), Part(f"{round(humidity)}%")]
        lines = [Line(tuple(main), main=True)]
        words = condition(values.get("weather_code"), self.tile.language)
        if words:
            lines.append(Line((Part(words),)))
        pressure = values.get("pressure_msl")
        if pressure is not None:
            lines.append(
                Line(
                    (Part(BAROMETER, icon=True), Part(pressure_text(pressure, metric)))
                )
            )
        return [*lines, *self._sun()]

    def _sun(self) -> list[Line]:
        daily = self.context.weather.daily
        day = daily.day_of(self.context.now.date())
        rise = daily.moment("sunrise", day) if day is not None else None
        sunset = daily.moment("sunset", day) if day is not None else None
        if rise is None or sunset is None:
            return []
        parts = (
            Part(SUNRISE, icon=True),
            Part(names.time_text(rise)),
            Part(""),
            Part(SUNSET, icon=True),
            Part(names.time_text(sunset)),
        )
        return [Line(parts)]

    def _lines(self, box: Box, lines: list[Line]) -> None:
        """Draw as many ``lines`` as fit, in the middle of ``box`` (the words
        above the temperature)."""
        small = self.size
        main = min(round(small * MAIN), round(height(box) / LINE))
        while len(lines) > 1 and self._total(lines, main, small) > height(box):
            lines = lines[:-1]
        if lines[1:] and lines[1].parts[0].icon is False:  # the words first
            lines[0], lines[1] = lines[1], lines[0]
        top = box[1] + (height(box) - self._total(lines, main, small)) / 2
        for line in lines:
            size = main if line.main else small
            self._line(box, top + size * LINE / 2, line, size)
            top += size * LINE

    @staticmethod
    def _total(lines: Sequence[Line], main: int, small: int) -> float:
        return sum((main if line.main else small) * LINE for line in lines)

    def _line(self, box: Box, middle: float, line: Line, size: int) -> None:
        """Draw the parts of ``line`` one after the other from the left of
        ``box``, smaller when they don't fit its width."""
        while size > MIN_TEXT and self._length(line, size) > width(box):
            size -= 1
        left = float(box[0])
        for part in line.parts:
            length = self._part_length(part, size, line.main)
            if part.icon:
                self.paint.icon((left + length / 2, middle), part.text, size)
            elif part.text:
                self.paint.text(
                    (left, middle), part.text, size, bold=line.main, anchor="lm"
                )
            left += length + size * GAP

    def _length(self, line: Line, size: int) -> float:
        lengths = [self._part_length(part, size, line.main) for part in line.parts]
        return sum(lengths) + size * GAP * (len(lengths) - 1)

    @staticmethod
    def _part_length(part: Part, size: int, bold: bool) -> float:
        if part.icon:
            return float(fonts.icon_font(size).getlength(part.text))
        return float(fonts.text_font(size, bold).getlength(part.text))
