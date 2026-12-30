"""The levels of the air, the UV index and the pollen, and their names.

- The European Air Quality Index (of the European Environment Agency, as
  Open-Meteo gives it): 0-20 good, 20-40 fair, 40-60 moderate, 60-80 poor,
  80-100 very poor, above 100 extremely poor.
- The UV index (WHO): 0-2 low, 3-5 moderate, 6-7 high, 8-10 very high, 11 and
  more extreme.
- The pollen in grains per m³: low, moderate, high, very high; the limits differ
  between the plants (a few grains of ragweed are a lot, birch flowers by
  thousands). Approximate limits, as several pollen services use them.

The names are in the languages of ePiframe's tiles (``[General] language``).
"""

from bisect import bisect_right
from dataclasses import dataclass

from epiframe.weather.stamp import round_half_up

AIR_LIMITS = (20, 40, 60, 80, 100)  # the start of the next level
UV_LIMITS = (3, 6, 8, 11)
POLLEN_LIMITS = {  # moderate, high, very high from
    "alder_pollen": (10, 50, 500),
    "birch_pollen": (10, 50, 500),
    "olive_pollen": (10, 50, 500),
    "grass_pollen": (5, 30, 100),
    "mugwort_pollen": (5, 20, 50),
    "ragweed_pollen": (3, 10, 30),
}
POOR = 3  # the air level from which it stands out (poor)
HIGH_UV = 2  # the UV level from which it stands out (high)
HIGH_POLLEN = 2  # the pollen level from which it stands out (high)
NO_POLLEN = 1.0  # grains per m³: less is none


def air_level(index: float) -> int:
    """0 good ... 5 extremely poor."""
    return bisect_right(AIR_LIMITS, index)


def uv_level(index: float) -> int:
    """0 low ... 4 extreme."""
    return bisect_right(UV_LIMITS, round_half_up(index))


def pollen_level(plant: str, grains: float) -> int:
    """0 low ... 3 very high (``grains`` per m³ of ``plant``)."""
    return bisect_right(POLLEN_LIMITS[plant], grains)


@dataclass(frozen=True)
class Phrases:
    """The texts of the tiles in one language."""

    air: tuple[str, ...]  # the six levels of the air
    uv: tuple[str, ...]  # the five levels of the UV index
    pollen: tuple[str, ...]  # the four levels of the pollen
    plants: tuple[str, ...]  # in the order of openmeteo.POLLEN
    feels: str  # "feels like 3°C"
    no_pollen: str
    no_data: str
    series: tuple[str, ...]  # in the order of drawing.SERIES


def _words(text: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in text.split("|"))


PHRASES = {
    "en": Phrases(
        _words("good|fair|moderate|poor|very poor|extremely poor"),
        _words("low|moderate|high|very high|extreme"),
        _words("low|moderate|high|very high"),
        _words("alder|birch|grass|mugwort|olive|ragweed"),
        "feels like {value}",
        "No pollen",
        "No data",
        _words(
            "temperature|feels like|precipitation|chance of rain|humidity|wind"
            "|pressure|clouds|UV index|air index|PM2.5|PM10"
        ),
    ),
    "pl": Phrases(
        _words("dobra|niezła|umiarkowana|zła|bardzo zła|skrajnie zła"),
        _words("niski|umiarkowany|wysoki|bardzo wysoki|ekstremalny"),
        _words("niskie|umiarkowane|wysokie|bardzo wysokie"),
        _words("olcha|brzoza|trawy|bylica|oliwka|ambrozja"),
        "odczuwalna {value}",
        "Brak pyłków",
        "Brak danych",
        _words(
            "temperatura|odczuwalna|opad|szansa opadu|wilgotność|wiatr"
            "|ciśnienie|chmury|indeks UV|indeks powietrza|PM2.5|PM10"
        ),
    ),
    "de": Phrases(
        _words("gut|ausreichend|mäßig|schlecht|sehr schlecht|extrem schlecht"),
        _words("niedrig|mäßig|hoch|sehr hoch|extrem"),
        _words("gering|mäßig|hoch|sehr hoch"),
        _words("Erle|Birke|Gräser|Beifuß|Olive|Ambrosia"),
        "gefühlt {value}",
        "Kein Pollenflug",
        "Keine Daten",
        _words(
            "Temperatur|gefühlt|Niederschlag|Regenrisiko|Feuchte|Wind"
            "|Luftdruck|Wolken|UV-Index|Luftindex|PM2.5|PM10"
        ),
    ),
    "fr": Phrases(
        _words("bon|moyen|dégradé|mauvais|très mauvais|extrêmement mauvais"),
        _words("faible|modéré|élevé|très élevé|extrême"),
        _words("faible|modéré|élevé|très élevé"),
        _words("aulne|bouleau|graminées|armoise|olivier|ambroisie"),
        "ressenti {value}",
        "Pas de pollen",
        "Pas de données",
        _words(
            "température|ressenti|précipitations|risque de pluie|humidité|vent"
            "|pression|nuages|indice UV|indice de l'air|PM2.5|PM10"
        ),
    ),
    "es": Phrases(
        _words("buena|razonable|regular|mala|muy mala|extremadamente mala"),
        _words("bajo|moderado|alto|muy alto|extremo"),
        _words("bajo|moderado|alto|muy alto"),
        _words("aliso|abedul|gramíneas|artemisa|olivo|ambrosía"),
        "sensación {value}",
        "Sin polen",
        "Sin datos",
        _words(
            "temperatura|sensación|precipitación|prob. de lluvia|humedad|viento"
            "|presión|nubes|índice UV|índice del aire|PM2.5|PM10"
        ),
    ),
    "it": Phrases(
        _words("buona|discreta|moderata|scadente|molto scadente|pessima"),
        _words("basso|moderato|alto|molto alto|estremo"),
        _words("basso|moderato|alto|molto alto"),
        _words("ontano|betulla|graminacee|artemisia|olivo|ambrosia"),
        "percepita {value}",
        "Nessun polline",
        "Nessun dato",
        _words(
            "temperatura|percepita|precipitazioni|prob. di pioggia|umidità|vento"
            "|pressione|nuvole|indice UV|indice dell'aria|PM2.5|PM10"
        ),
    ),
    "nl": Phrases(
        _words("goed|redelijk|matig|slecht|zeer slecht|extreem slecht"),
        _words("laag|matig|hoog|zeer hoog|extreem"),
        _words("laag|matig|hoog|zeer hoog"),
        _words("els|berk|grassen|bijvoet|olijf|ambrosia"),
        "voelt als {value}",
        "Geen pollen",
        "Geen gegevens",
        _words(
            "temperatuur|gevoel|neerslag|kans op regen|vochtigheid|wind"
            "|luchtdruk|bewolking|UV-index|luchtindex|PM2.5|PM10"
        ),
    ),
    "pt": Phrases(
        _words("boa|razoável|moderada|má|muito má|extremamente má"),
        _words("baixo|moderado|alto|muito alto|extremo"),
        _words("baixo|moderado|alto|muito alto"),
        _words("amieiro|bétula|gramíneas|artemísia|oliveira|ambrósia"),
        "sensação {value}",
        "Sem pólen",
        "Sem dados",
        _words(
            "temperatura|sensação|precipitação|prob. de chuva|humidade|vento"
            "|pressão|nuvens|índice UV|índice do ar|PM2.5|PM10"
        ),
    ),
    "cs": Phrases(
        _words("dobrá|přijatelná|zhoršená|špatná|velmi špatná|extrémně špatná"),
        _words("nízký|střední|vysoký|velmi vysoký|extrémní"),
        _words("nízká|střední|vysoká|velmi vysoká"),
        _words("olše|bříza|trávy|pelyněk|olivovník|ambrozie"),
        "pocitově {value}",
        "Žádný pyl",
        "Žádná data",
        _words(
            "teplota|pocitově|srážky|šance srážek|vlhkost|vítr"
            "|tlak|oblačnost|UV index|index ovzduší|PM2.5|PM10"
        ),
    ),
}


def phrases(code: str) -> Phrases:
    return PHRASES.get(code, PHRASES["en"])
