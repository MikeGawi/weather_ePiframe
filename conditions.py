"""The weather in words: the WMO weather codes of Open-Meteo grouped into the
conditions people say ("Overcast", "Snow showers"), in the languages of
ePiframe's tiles (``[General] language``)."""

GROUPS = (  # the conditions, with their WMO codes
    (0,),  # clear
    (1,),  # mainly clear
    (2,),  # partly cloudy
    (3,),  # overcast
    (45, 48),  # fog
    (51, 53, 55),  # drizzle
    (56, 57),  # freezing drizzle
    (61,),  # light rain
    (63,),  # rain
    (65,),  # heavy rain
    (66, 67),  # freezing rain
    (71,),  # light snow
    (73, 75, 77),  # snow
    (80, 81),  # rain showers
    (82,),  # heavy rain showers
    (85, 86),  # snow showers
    (95,),  # thunderstorm
    (96, 99),  # thunderstorm with hail
)
GROUP_OF = {code: number for number, codes in enumerate(GROUPS) for code in codes}


def _words(text: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in text.split("|"))


TEXTS = {
    "en": _words(
        "Clear|Mainly clear|Partly cloudy|Overcast|Fog|Drizzle|Freezing drizzle"
        "|Light rain|Rain|Heavy rain|Freezing rain|Light snow|Snow|Rain showers"
        "|Heavy showers|Snow showers|Thunderstorm|Thunderstorm with hail"
    ),
    "pl": _words(
        "Bezchmurnie|Przeważnie bezchmurnie|Częściowe zachmurzenie|Pochmurno|Mgła"
        "|Mżawka|Marznąca mżawka|Słaby deszcz|Deszcz|Ulewa|Marznący deszcz"
        "|Słaby śnieg|Śnieg|Przelotny deszcz|Silne przelotne opady"
        "|Przelotny śnieg|Burza|Burza z gradem"
    ),
    "de": _words(
        "Klar|Überwiegend klar|Teilweise bewölkt|Bedeckt|Nebel|Nieselregen"
        "|Gefrierender Niesel|Leichter Regen|Regen|Starkregen|Gefrierender Regen"
        "|Leichter Schnee|Schnee|Regenschauer|Starke Schauer|Schneeschauer"
        "|Gewitter|Gewitter mit Hagel"
    ),
    "fr": _words(
        "Dégagé|Plutôt dégagé|Partiellement nuageux|Couvert|Brouillard|Bruine"
        "|Bruine verglaçante|Pluie faible|Pluie|Forte pluie|Pluie verglaçante"
        "|Neige faible|Neige|Averses|Fortes averses|Averses de neige|Orage"
        "|Orage avec grêle"
    ),
    "es": _words(
        "Despejado|Mayormente despejado|Parcialmente nublado|Cubierto|Niebla"
        "|Llovizna|Llovizna helada|Lluvia débil|Lluvia|Lluvia fuerte"
        "|Lluvia helada|Nieve débil|Nieve|Chubascos|Chubascos fuertes"
        "|Chubascos de nieve|Tormenta|Tormenta con granizo"
    ),
    "it": _words(
        "Sereno|Prevalentemente sereno|Parzialmente nuvoloso|Coperto|Nebbia"
        "|Pioviggine|Pioviggine gelata|Pioggia debole|Pioggia|Pioggia forte"
        "|Pioggia gelata|Neve debole|Neve|Rovesci|Forti rovesci"
        "|Rovesci di neve|Temporale|Temporale con grandine"
    ),
    "nl": _words(
        "Helder|Overwegend helder|Half bewolkt|Bewolkt|Mist|Motregen"
        "|IJzel (motregen)|Lichte regen|Regen|Zware regen|IJzel|Lichte sneeuw"
        "|Sneeuw|Regenbuien|Zware buien|Sneeuwbuien|Onweer|Onweer met hagel"
    ),
    "pt": _words(
        "Limpo|Predominantemente limpo|Parcialmente nublado|Encoberto|Nevoeiro"
        "|Chuvisco|Chuvisco gelado|Chuva fraca|Chuva|Chuva forte|Chuva gelada"
        "|Neve fraca|Neve|Aguaceiros|Aguaceiros fortes|Aguaceiros de neve"
        "|Trovoada|Trovoada com granizo"
    ),
    "cs": _words(
        "Jasno|Skoro jasno|Polojasno|Zataženo|Mlha|Mrholení|Mrznoucí mrholení"
        "|Slabý déšť|Déšť|Silný déšť|Mrznoucí déšť|Slabé sněžení|Sněžení"
        "|Přeháňky|Silné přeháňky|Sněhové přeháňky|Bouřka|Bouřka s kroupami"
    ),
}


def condition(code: float | None, language: str) -> str:
    """The weather of a WMO ``code`` in words (empty: an unknown code)."""
    group = GROUP_OF.get(int(code)) if code is not None else None
    if group is None:
        return ""
    return TEXTS.get(language, TEXTS["en"])[group]
