<img src="https://github.com/MikeGawi/weather_ePiframe/blob/master/assets/weather.png" width="800">

<img src="https://github.com/MikeGawi/weather_ePiframe/blob/master/assets/details-chart.png" width="800">

# Weather_ePiframe

<img src="https://raw.githubusercontent.com/MikeGawi/weather_ePiframe/badges/tests.svg" alt="tests"> <img src="https://raw.githubusercontent.com/MikeGawi/weather_ePiframe/badges/coverage.svg" alt="coverage"> <img src="https://raw.githubusercontent.com/MikeGawi/weather_ePiframe/badges/ruff.svg" alt="ruff"> <img src="https://raw.githubusercontent.com/MikeGawi/weather_ePiframe/badges/mypy.svg" alt="mypy"> <img src="https://raw.githubusercontent.com/MikeGawi/weather_ePiframe/badges/epiframe.svg" alt="ePiframe">

Shows the weather now, the next hours and days, meteograms, the air quality, the pollen and the UV index in tiles on
[ePiframe](https://github.com/MikeGawi/ePiframe). The data come from [Open-Meteo](https://open-meteo.com/): no
account, no API key.

This plugin has been created with the [ePiframe_plugin](https://github.com/MikeGawi/ePiframe_plugin) template.

## Requirements

* [ePiframe](https://github.com/MikeGawi/ePiframe) 2.7 or newer (kinds of tile). An older ePiframe doesn't load the
  plugin and says so in the log and on the *Plugins* page.
* The internet. Nothing else to install, no key.

## How it works

* Each view is a **kind of tile**, placed on the *Tiles* page of the WebUI (*Plugins → Tiles*) in any size: *small*,
  *wide*, *large*, a *strip* along an edge or *cells* (any rectangle of cells). Every kind draws what fits the room it
  got: a wide tile puts things side by side, a tall one one below the other.

  | Kind | Shows | Settings of the tile |
  |------|-------|----------------------|
  | *Weather now* | the icon and the temperature; with room: feels like, humidity, wind | |
  | *Weather today* | the day's icon, the highest and the lowest temperature, the chance of rain; in a wide tile sunrise and sunset | |
  | *Next days* | the days from today: icon, highest and lowest (up to 16 days) | *Days*: `auto` (as many as fit) or 1-16 |
  | *Next hours* | the hours from now: time, icon, temperature | *Hours*: `auto` or 1-16, *Every*: 1, 2, 3 or 6 hours |
  | *Meteogram* | the chosen series of the next hours, each in a band of its own with its range, the hours and the days under them | *Series*: any of temperature, feels like, precipitation, chance of rain, humidity, wind, pressure, clouds, UV index, air index, PM2.5, PM10; *Hours*: 12-168 |
  | *Air quality* | the European Air Quality Index and its level (marked from *poor*); with room PM2.5 and PM10 | |
  | *Pollen* | the plants in flower now and their levels, the highest first | *Plants*: any of alder, birch, grass, mugwort, olive, ragweed |
  | *UV index* | the UV index now and its level (marked from *high*); with room today's highest | |
  | *Weather details* | a big icon and the weather in words, the temperature with one decimal and the humidity, the pressure, sunrise and sunset; what doesn't fit goes (first the sun, then the pressure) | |
  | *Meteogram with axes* | panels one below the other, each with an axis on both sides: the temperature with the dew point (dashed, the room between them dotted), the precipitation (bars, snow hatched) with the humidity, the pressure in hPa and mm Hg (imperial: inHg), the wind with the gusts in km/h and m/s (imperial: mph and knots); the days and the hours above, dashed lines every 3 hours (6 or 12 in a longer one), the night dotted | *Panels*: any of temperature, precipitation, pressure, wind (default the first three); *Hours*: 24-168 (default 72) |

  The kinds with settings can be placed more than once: e.g. the next 3 days in one tile and a week in another, or a
  meteogram of the temperature and one of the air.
* The levels: the European Air Quality Index of the European Environment Agency (0-20 good, 20-40 fair, 40-60
  moderate, 60-80 poor, 80-100 very poor, more extremely poor); the UV index of the WHO (0-2 low, 3-5 moderate, 6-7
  high, 8-10 very high, 11+ extreme); the pollen in grains per m³, with limits of each plant (a few grains of ragweed
  are a lot, birch flowers by thousands).
* The air quality comes from the forecast of the Copernicus Atmosphere Monitoring Service (CAMS: a model, about 11 km
  in Europe, 45 km elsewhere), not from measuring stations. The pollen is only in Europe, in the season of each plant;
  out of it the tile says *No pollen*.
* The look follows the tile theme of ePiframe (light, dark, clear on the photo) in the colors of the display; the
  texts follow `[General] language` of ePiframe (en, pl, de, fr, es, it, nl, pt, cs) and the units `[General] units`
  (metric: °C, km/h, mm; imperial: °F, mph, inches).
* The weather is read every `refresh_minutes` (30 by default) and at midnight; a change is put on the photo without
  a new photo, within the working hours, not more often than `overlay_interval` of ePiframe; a small change on a black
  and white Waveshare panel gets a partial refresh. Two requests a refresh: about a hundred a day, far below the free
  limit of Open-Meteo (10,000 a day; a request of many values counts as a few).
* Without the internet the last data are shown, with "as of 30 Dec 18:00" once they are older than two refreshes. The
  problem is shown at once on the *Diagnostics* page of the WebUI, in `epiframe doctor` and in the problem entity of
  Home Assistant, and comes to the Telegram chat of `notify_chat_id` when it has lasted an hour.
* *Tools → Refresh Weather* in the WebUI (also `/weather` in the Telegram bot and `/api/action=weather`) reads the
  weather at once and shows it: an error says what is wrong.
* With Home Assistant on in ePiframe (`[Home Assistant] use_mqtt`, ePiframe 2.7) the frame's device gets the sensors
  *Outdoor air quality (European AQI)*, *Outdoor PM2.5* and *Outdoor PM10* (µg/m³): the air now, read once a minute
  from the kept data, *unknown* without them. They go when the plugin is disabled.

**_NOTE_** - the plugin is independent from the weather stamp of ePiframe (`[Weather]`, OpenWeather with a key): use
either or both. Only the place (`lat`, `lon`) is shared when the plugin has none of its own.

## Installation

On ePiframe 2.7 or newer: *Plugins - Install* in the WebUI, then restart the service (*Tools - Restart Service*).

By hand, on working ePiframe:

* Clone to ePiframe plugins path:
	```
	cd <ePiframe path>/plugins
	git clone https://github.com/MikeGawi/weather_ePiframe weather_ePiframe
	```

OR

* Download and extract:
	```
	cd <ePiframe path>/plugins
	wget -q https://github.com/MikeGawi/weather_ePiframe/archive/master.zip -O weather_ePiframe.zip
	unzip weather_ePiframe.zip
	mv weather_ePiframe-master weather_ePiframe
	rm weather_ePiframe.zip
	```

With the ePiframe DEB package the plugins folder is */var/lib/epiframe/plugins* (owned by the `epiframe` user:
`cd /var/lib/epiframe/plugins` and `sudo -u epiframe git clone ...`).

The plugin folder name must stay a valid Python name (letters, digits, `_`), e.g. `weather_ePiframe`: ePiframe
skips plugins in folders with dashes or dots.

## Configuration

* Configure with the file [*config.cfg*](https://github.com/MikeGawi/weather_ePiframe/blob/master/config.cfg) inside
  *ePiframe_path/plugins/weather_ePiframe*

OR

* In ePiframe WebUI (if enabled) under *Plugins - Weather*

| Entry | Default | |
|-------|---------|---|
| `is_enabled` | `0` | Turn the plugin on |
| `latitude` | empty | The latitude of the place in degrees (-90 to 90); empty: `lat` of ePiframe's `[Weather]` |
| `longitude` | empty | The longitude of the place in degrees (-180 to 180); empty: `lon` of ePiframe's `[Weather]` |
| `refresh_minutes` | `30` | Read the weather every this many minutes, at least 10 (also at midnight) |

Check the configuration with `epiframe check-config`, restart the ePiframe service (*Tools - Restart Service* in the
WebUI or `sudo systemctl restart ePiframe`) and place the tiles on the *Tiles* page.

## Development

The tests run in the ePiframe environment (a checkout of ePiframe 2.7 or newer, set up with `uv sync`; the test
fixtures are in `epiframe.plugins.testing`):

```
cd <ePiframe checkout>/plugins
git clone https://github.com/MikeGawi/weather_ePiframe weather_ePiframe
cd weather_ePiframe
uv run --project ../.. ruff check . && uv run --project ../.. ruff format --check .
uv run --project ../.. pytest --cov
(cd .. && uv run --project .. mypy --config-file weather_ePiframe/pyproject.toml -p weather_ePiframe)
```

The [workflow](.github/workflows/plugin.yml) runs the same on every push and pull request (the shared workflow of
[ePiframe_plugin](https://github.com/MikeGawi/ePiframe_plugin/blob/master/docs/SETUP.md#ci-and-badges)) and keeps
the badges up to date.

## Data and license

[LGPL-2.1](LICENSE). The fonts and the drawing come from ePiframe.

* [Weather data by Open-Meteo.com](https://open-meteo.com/), under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The free API of Open-Meteo is for non-commercial use
  ([terms](https://open-meteo.com/en/terms)), e.g. a photo frame at home.
* The air quality and the pollen: CAMS European air quality forecasts, ENSEMBLE data, and CAMS global atmospheric
  composition forecasts. Copernicus Atmosphere Monitoring Service (CAMS) Atmosphere Data Store (ADS), through
  Open-Meteo. The tiles show the data as they come, rounded, with their levels.
