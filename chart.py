"""The ``chart`` tile: a meteogram with axes, after the classic ICM one.

Bands one below the other (*Panels*): the temperature with the dew point
(dashed, the room between them stippled), the precipitation (bars, snow
hatched) with the humidity, the pressure (stippled below its line), the wind
with the gusts (dashed). Each band has its axis on the left and a second one on
the right (the pressure in mm Hg or inHg, the wind in m/s or knots, the
humidity), with labels turned by 90° when there is room. Above them the days
and the hours; dashed vertical lines every 3 hours (6, 12 in a longer chart),
the night stippled. The fills are dot patterns in the ink of the tile: tiles
are not dithered and e-Paper has no grays.
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from itertools import pairwise

from PIL import Image, ImageChops, ImageDraw

from epiframe import fonts
from epiframe.tiles import names
from epiframe.tiles.paint import MIN_TEXT, Box
from epiframe.tiles.theme import Ink

from .drawing import WeatherPainter, height, width

PANELS = ("temperature", "precipitation", "pressure", "wind")
WEIGHTS = {"temperature": 1.2, "precipitation": 1.0, "pressure": 1.1, "wind": 1.0}
MM_OF_MERCURY = 0.750062  # in a hPa
INCHES_OF_MERCURY = 0.02953
KNOTS = 0.868976  # in a mph
STEPS = (1, 2, 2.5, 5, 10)  # of a power of ten: the steps of an axis
WHOLE = (1, 2, 5, 10)  # the steps of the temperature: whole degrees
BAND = 2  # px between the dots of the band between temperature and dew point
AREA = 3  # ... of the area below the pressure
NIGHT = 5  # ... of the night
LINE = 1.3  # the height of a line of text, of its size

Values = Sequence[float | None]
Point = tuple[float, float]


@dataclass(frozen=True)
class Scale:
    """An axis: from ``low`` to ``high`` by ``step``."""

    low: float
    high: float
    step: float

    @classmethod
    def of(
        cls,
        values: Values,
        ticks: int,
        *,
        floor: float | None = None,
        steps: Sequence[float] = STEPS,
    ) -> "Scale":
        """A scale of round ``steps`` over ``values`` (from ``floor`` when
        given; 0 to 1 without any value)."""
        known = [value for value in values if value is not None] or [0.0]
        low = floor if floor is not None else min(known)
        high = max([*known, low])
        raw = (high - low) / max(ticks, 1) or 1
        power = 10 ** math.floor(math.log10(raw))
        step = next(part * power for part in steps if part * power >= raw)
        bottom = math.floor(low / step) * step
        top = math.ceil(high / step) * step
        return cls(bottom, top if top > bottom else bottom + step, step)

    @property
    def ticks(self) -> list[float]:
        count = round((self.high - self.low) / self.step)
        return [self.low + number * self.step for number in range(count + 1)]

    def part(self, value: float) -> float:
        """Where ``value`` is: 0 at the bottom, 1 at the top."""
        return (min(max(value, self.low), self.high) - self.low) / (
            self.high - self.low
        )


def tick_text(value: float, step: float) -> str:
    """``5``, ``2.5``, ``0.25``: as many decimals as the step has."""
    _, _, fraction = f"{step:g}".partition(".")
    decimals = len(fraction)
    return f"{value + 0.0:.{decimals}f}"


@dataclass(frozen=True)
class Panel:
    """One band: its series, axes and labels."""

    key: str
    scale: Scale
    left: tuple[str, str]  # the label of the left axis: name, unit
    right: tuple[str, str]
    right_text: Callable[[float, float], str]  # (value, part) -> the right tick
    second: Scale | None = None  # of the series of the right axis (the humidity)


class ChartPainter(WeatherPainter):
    kinds = (*WeatherPainter.kinds, "chart")

    def _chart(self, box: Box) -> None:
        times = self._window()
        keys = self.tile.settings.get("panels", ",".join(PANELS[:3])).split(",")
        chosen = [key for key in PANELS if key in keys]
        if not (chosen and len(times) > 1):
            self._no_data(box)
            return
        self.times = times
        self.small = max(MIN_TEXT, round(self.size * 0.8))
        self._draw_chart(box, chosen)

    # ------------------------------------------------------------- layout

    def _draw_chart(self, box: Box, chosen: list[str]) -> None:
        line = self.small * LINE
        header = 2 * line if height(box) >= 6 * line else line
        fitting = max(1, int((height(box) - header) // (3 * line)))
        chosen = chosen[:fitting]
        labels = width(box) >= 5 * self.cell or (
            width(box) >= 3 * self.cell and height(box) >= 2 * self.cell
        )
        plots = self._plots(box, chosen, header, labels)
        panels = [
            self._panel(key, plot) for key, plot in zip(chosen, plots, strict=True)
        ]
        self._fills(panels, plots)
        self._night(plots)
        self._verticals(plots)
        self._header(plots[0], header)
        for panel, plot in zip(panels, plots, strict=True):
            self._grid(panel, plot)
            self._curves(panel, plot)
            self.paint.draw.rectangle(
                plot, outline=self.paint.theme.ink(Ink.TEXT), width=1
            )
            if labels:
                self._labels(panel, plot, box)

    def _plots(
        self, box: Box, chosen: list[str], header: float, labels: bool
    ) -> list[Box]:
        """The boxes of the bands (without their axes)."""
        numbers = fonts.text_font(self.small).getlength("1020")
        label = 2 * self.small * LINE if labels else 0
        side = round(label + numbers + self.small * 0.6)
        left, right = box[0] + side, box[2] - side
        top, bottom = box[1] + round(header), box[3] - self.small // 2
        gap = round(self.small * 1.2)  # the ticks of two bands apart
        room = bottom - top - gap * (len(chosen) - 1)
        total = sum(WEIGHTS[key] for key in chosen)
        plots, at = [], float(top)
        for key in chosen:
            size = room * WEIGHTS[key] / total
            plots.append((left, round(at), right, round(at + size)))
            at += size + gap
        return plots

    def _ticks(self, plot: Box) -> int:
        return max(1, min(5, int(height(plot) // (self.small * LINE))))

    # ------------------------------------------------------------- panels

    def _column(self, name: str) -> list[float | None]:
        hourly = self.context.weather.hourly
        return [hourly.number(name, index) for index in self.times]

    def _panel(self, key: str, plot: Box) -> Panel:
        return {
            "temperature": self._temperature,
            "precipitation": self._precipitation,
            "pressure": self._pressure,
            "wind": self._wind,
        }[key](self._ticks(plot))

    def _name(self, number: int) -> str:
        return self.phrases.series[number]

    def _temperature(self, ticks: int) -> Panel:
        values = [*self._column("temperature_2m"), *self._column("dew_point_2m")]
        unit = "(°C)" if self.context.metric else "(°F)"
        scale = Scale.of(values, ticks, steps=WHOLE)
        label = (self._name(0), unit)
        return Panel(
            "temperature",
            scale,
            label,
            label,
            lambda value, _: tick_text(value, scale.step),
        )

    def _precipitation(self, ticks: int) -> Panel:
        least = 1.0 if self.context.metric else 0.04
        scale = Scale.of([*self._column("precipitation"), least], ticks, floor=0)
        humidity = [
            value for value in self._column("relative_humidity_2m") if value is not None
        ]
        low = 50 if humidity and min(humidity) >= 50 else 0
        unit = "(mm/h)" if self.context.metric else "(in/h)"
        return Panel(
            "precipitation",
            scale,
            (self._name(2), unit),
            (self._name(4), "(%)"),
            lambda _, part: f"{round(low + part * (100 - low))}",
            Scale(low, 100, 100 - low),
        )

    def _pressure(self, ticks: int) -> Panel:
        scale = Scale.of(self._column("pressure_msl"), ticks)
        metric = self.context.metric
        factor, unit = (
            (MM_OF_MERCURY, "(mm Hg)") if metric else (INCHES_OF_MERCURY, "(inHg)")
        )
        decimals = 0 if metric else 2
        return Panel(
            "pressure",
            scale,
            (self._name(6), "(hPa)"),
            (self._name(6), unit),
            lambda value, _: f"{value * factor:.{decimals}f}",
        )

    def _wind(self, ticks: int) -> Panel:
        values = [*self._column("wind_speed_10m"), *self._column("wind_gusts_10m")]
        scale = Scale.of(values, ticks, floor=0)
        metric = self.context.metric
        factor, units = (
            (1 / 3.6, ("(km/h)", "(m/s)")) if metric else (KNOTS, ("(mph)", "(kn)"))
        )
        return Panel(
            "wind",
            scale,
            (self._name(5), units[0]),
            (self._name(5), units[1]),
            lambda value, _: f"{value * factor:.0f}",
        )

    # ------------------------------------------------------------- places

    def _x(self, plot: Box, number: float) -> float:
        return plot[0] + width(plot) * number / (len(self.times) - 1)

    def _y(self, plot: Box, scale: Scale, value: float) -> float:
        return plot[3] - scale.part(value) * height(plot)

    def _points(self, plot: Box, scale: Scale, values: Values) -> list[list[Point]]:
        """The points of ``values``: one list for each run without a gap."""
        runs: list[list[Point]] = [[]]
        for number, value in enumerate(values):
            if value is None:
                runs.append([])
                continue
            runs[-1].append((self._x(plot, number), self._y(plot, scale, value)))
        return [run for run in runs if len(run) > 1]

    # -------------------------------------------------------------- fills

    def _fills(self, panels: list[Panel], plots: list[Box]) -> None:
        """The stippled band of the dew point and the area of the pressure."""
        for panel, plot in zip(panels, plots, strict=True):
            if panel.key == "temperature":
                upper = self._column("temperature_2m")
                lower = self._column("dew_point_2m")
                self._between(plot, panel.scale, (upper, lower), BAND)
            elif panel.key == "pressure":
                values = self._column("pressure_msl")
                floor = [panel.scale.low] * len(values)
                self._between(plot, panel.scale, (values, floor), AREA)

    def _between(
        self, plot: Box, scale: Scale, lines: tuple[Values, Values], spacing: int
    ) -> None:
        """Stipple the room between two lines of values."""
        upper, lower = lines
        both = [
            (number, a, b)
            for number, (a, b) in enumerate(zip(upper, lower, strict=True))
            if a is not None and b is not None
        ]
        if len(both) < 2:
            return
        top = [(self._x(plot, n), self._y(plot, scale, a)) for n, a, _ in both]
        bottom = [
            (self._x(plot, n), self._y(plot, scale, b)) for n, _, b in reversed(both)
        ]
        region = Image.new("L", self.tile.image.size, 0)
        ImageDraw.Draw(region).polygon(top + bottom, fill=255)
        self._stipple(region, spacing)

    def _night(self, plots: list[Box]) -> None:
        """Stipple the hours of the night over all the bands."""
        region = Image.new("L", self.tile.image.size, 0)
        draw = ImageDraw.Draw(region)
        for number, day in enumerate(self._column("is_day")[:-1]):
            if day == 0:
                for plot in plots:
                    box = (
                        self._x(plot, number),
                        plot[1],
                        self._x(plot, number + 1),
                        plot[3],
                    )
                    draw.rectangle(box, fill=255)
        self._stipple(region, NIGHT)

    def _stipple(self, region: Image.Image, spacing: int) -> None:
        """Dots every ``spacing`` pixels (every other row shifted) in ``region``."""
        found = region.getbbox()
        if found is None:
            return
        left, top, right, bottom = found
        pattern = Image.new("L", region.size, 0)
        dots = [
            (x, y)
            for y in range(top - top % spacing, bottom, spacing)
            for x in range(
                left - left % spacing + (y // spacing % 2) * (spacing // 2),
                right,
                spacing,
            )
        ]
        ImageDraw.Draw(pattern).point(dots, fill=255)
        mask = ImageChops.multiply(pattern, region)
        self.tile.image.paste(
            self.paint.theme.ink(Ink.TEXT), (0, 0, *region.size), mask
        )

    # ------------------------------------------------------------- the time

    @property
    def _every(self) -> int:
        """The hours between the vertical lines."""
        count = len(self.times)
        return 3 if count <= 73 else 6 if count <= 121 else 12

    def _marks(self) -> list[tuple[int, datetime]]:
        hourly = self.context.weather.hourly
        return [
            (number, hourly.times[index])
            for number, index in enumerate(self.times)
            if hourly.times[index].hour % self._every == 0
        ]

    def _verticals(self, plots: list[Box]) -> None:
        """Dashed lines every few hours, longer dashes at midnight."""
        draw = self.paint.draw
        for number, time in self._marks():
            midnight = time.hour == 0
            ink = self.paint.theme.ink(Ink.TEXT if midnight else Ink.MUTED)
            dash, gap = (6, 2) if midnight else (2, 4)
            for plot in plots:
                x = round(self._x(plot, number))
                for y in range(plot[1], plot[3], dash + gap):
                    draw.line((x, y, x, min(y + dash - 1, plot[3])), ink)

    def _header(self, plot: Box, header: float) -> None:
        """The hours above the bands and the days above them (when there is
        room for two lines)."""
        line = self.small * LINE
        if self._every >= 12:  # several days: their names, no hours
            self._day_labels(plot, plot[1] - self.small * 0.3, short=True)
            return
        spacing = width(plot) * self._every / (len(self.times) - 1)
        needed = fonts.text_font(self.small).getlength("00") * 1.4
        every = math.ceil(needed / spacing)  # of the lines: one with its hour
        for count, (number, time) in enumerate(self._marks()):
            if count % every == 0:
                place = (self._x(plot, number), plot[1] - self.small * 0.3)
                self.paint.text(
                    place, f"{time.hour:02}", self.small, ink=Ink.MUTED, anchor="mb"
                )
        if header >= 2 * line:
            self._day_labels(plot, plot[1] - line)

    def _day_labels(self, plot: Box, bottom: float, *, short: bool = False) -> None:
        """The name and the date of each day, in the middle of its part."""
        hourly = self.context.weather.hourly
        days: dict[object, list[int]] = {}
        for number, index in enumerate(self.times):
            days.setdefault(hourly.times[index].date(), []).append(number)
        labels = [
            (self._day_label(hourly.times[self.times[numbers[0]]], short), numbers)
            for numbers in days.values()
        ]
        font = fonts.text_font(self.small)
        day = width(plot) * 24 / (len(self.times) - 1)
        widest = max(font.getlength(label) for label, _ in labels)
        every = math.ceil(widest / (day * 0.9))  # of the days: one with its name
        for count, (label, numbers) in enumerate(labels):
            start, end = self._x(plot, numbers[0]), self._x(plot, numbers[-1])
            if count % every == 0 and font.getlength(label) <= (end - start) * 0.9:
                place = ((start + end) / 2, bottom)
                self.paint.text(place, label, self.small, anchor="mb")

    def _day_label(self, time: datetime, short: bool) -> str:
        """``wt, 24.11`` (``short``: ``wt``)."""
        name = names.day_name(time.date(), self.tile.language, short=True)
        return name if short else f"{name}, {time.day:02}.{time.month:02}"

    # -------------------------------------------------------------- axes

    def _grid(self, panel: Panel, plot: Box) -> None:
        """Dotted lines at the ticks, the values left and right."""
        draw, ink = self.paint.draw, self.paint.theme.ink(Ink.MUTED)
        scale = panel.scale
        for value in scale.ticks:
            y = round(self._y(plot, scale, value))
            draw.point([(x, y) for x in range(plot[0], plot[2], 3)], ink)
            left = (plot[0] - self.small * 0.3, y)
            right = (plot[2] + self.small * 0.3, y)
            self.paint.text(left, tick_text(value, scale.step), self.small, anchor="rm")
            self.paint.text(
                right,
                panel.right_text(value, scale.part(value)),
                self.small,
                anchor="lm",
            )

    def _labels(self, panel: Panel, plot: Box, box: Box) -> None:
        middle = (plot[1] + plot[3]) / 2
        self._turned(panel.left, box[0], middle, height(plot), left=True)
        self._turned(panel.right, box[2], middle, height(plot), left=False)

    def _turned(
        self,
        lines: tuple[str, str],
        edge: float,
        middle: float,
        room: float,
        *,
        left: bool,
    ) -> None:
        """Two lines turned by 90° at ``edge`` (read upwards on the left,
        downwards on the right), smaller when longer than ``room``."""
        size = self.small
        while (
            size > MIN_TEXT
            and max(fonts.text_font(size).getlength(text) for text in lines) > room
        ):
            size -= 1
        font = fonts.text_font(size)
        step = round(size * 1.15)
        longest = math.ceil(max(font.getlength(text) for text in lines)) + 2
        layer = Image.new("L", (longest, step * 2), 0)
        draw = ImageDraw.Draw(layer)
        for number, text in enumerate(lines):
            draw.text((longest / 2, number * step), text, 255, font, "ma")
        layer = layer.rotate(90 if left else -90, expand=True)
        x = edge if left else edge - layer.width
        place = (round(x), round(middle - layer.height / 2))
        self.tile.image.paste(
            self.paint.theme.ink(Ink.TEXT),
            (*place, place[0] + layer.width, place[1] + layer.height),
            layer,
        )

    # ------------------------------------------------------------- series

    def _curves(self, panel: Panel, plot: Box) -> None:
        scale = panel.scale
        if panel.key == "temperature":
            self._line(plot, scale, self._column("temperature_2m"), Ink.ACCENT)
            self._line(plot, scale, self._column("dew_point_2m"), Ink.TEXT, dashed=True)
        elif panel.key == "precipitation":
            self._bars(plot, scale)
            humidity = panel.second or scale
            self._line(plot, humidity, self._column("relative_humidity_2m"), Ink.TEXT)
        elif panel.key == "pressure":
            self._line(plot, scale, self._column("pressure_msl"), Ink.TEXT)
        else:
            self._line(plot, scale, self._column("wind_speed_10m"), Ink.TEXT)
            self._line(
                plot, scale, self._column("wind_gusts_10m"), Ink.TEXT, dashed=True
            )

    def _line(
        self, plot: Box, scale: Scale, values: Values, ink: Ink, *, dashed: bool = False
    ) -> None:
        color = self.paint.theme.ink(ink)
        thick = max(2, self.cell // 80)
        for run in self._points(plot, scale, values):
            if dashed:
                self._dashed(run, color, thick)
            else:
                self.paint.draw.line(run, color, thick, joint="curve")

    def _dashed(
        self, points: list[Point], color: tuple[int, int, int], thick: int
    ) -> None:
        """A dashed line along ``points``: 5 px on, 3 px off."""
        done = 0.0
        for (x0, y0), (x1, y1) in pairwise(points):
            length = math.hypot(x1 - x0, y1 - y0)
            for step in range(int(length) + 1):
                if (done + step) % 8 < 5:
                    x = x0 + (x1 - x0) * step / length
                    y = y0 + (y1 - y0) * step / length
                    self.paint.draw.rectangle(
                        (
                            round(x),
                            round(y),
                            round(x) + thick - 1,
                            round(y) + thick - 1,
                        ),
                        color,
                    )
            done += length

    def _bars(self, plot: Box, scale: Scale) -> None:
        """The precipitation of each hour; snow hatched (every other row in the
        color of the card)."""
        draw, theme = self.paint.draw, self.paint.theme
        half = max(1, round(width(plot) / len(self.times) * 0.3))
        snow = self._column("snowfall")
        for number, value in enumerate(self._column("precipitation")):
            if not value:
                continue
            x, y = round(self._x(plot, number)), round(self._y(plot, scale, value))
            bar = (max(plot[0], x - half), y, min(plot[2], x + half), plot[3])
            draw.rectangle(bar, theme.ink(Ink.ACCENT))
            if snow[number]:
                for row in range(y, plot[3], 2):
                    draw.line((bar[0], row, bar[2], row), theme.ground)
