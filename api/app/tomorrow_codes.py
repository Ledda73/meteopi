"""Correspondance codes Tomorrow.io → codes WMO (pour réutiliser icônes/libellés).

Les codes "historiques" (1xxx/2xxx/4xxx/5xxx/6xxx/7xxx/8xxx) sont mappés
exactement quand connus ; les autres retombent sur une heuristique par
famille de milliers, puis sur "couvert".
"""
from __future__ import annotations

TOMORROW_TO_WMO: dict[int, int] = {
    1000: 0,   # clear
    1001: 3,   # cloudy
    1100: 1,   # mostly clear
    1101: 3,   # overcast
    1102: 2,   # partly cloudy
    1103: 3,   # mostly cloudy
    2000: 45,  # fog
    2100: 45,  # light fog
    4000: 51,  # drizzle
    4001: 63,  # rain
    4200: 61,  # light rain
    4201: 63,  # rain
    4202: 65,  # heavy rain
    4203: 65,  # very heavy rain
    4204: 66,  # freezing drizzle
    4205: 67,  # freezing rain
    4206: 67,  # heavy freezing rain
    5000: 73,  # snow
    5001: 77,  # flurries
    5100: 71,  # light snow
    5101: 73,  # snow
    5102: 75,  # heavy snow
    5103: 85,  # light snow showers
    5104: 86,  # snow showers
    5105: 86,  # heavy snow showers
    6000: 77,  # ice pellets
    6001: 77,  # light ice pellets
    6002: 57,  # ice pellets
    6003: 56,  # light freezing drizzle
    6004: 56,  # freezing drizzle
    6200: 66,  # light freezing rain
    6201: 67,  # freezing rain
    6202: 67,  # heavy freezing rain
    7000: 95,  # thunderstorm
    7101: 95,  # thunderstorm
    7102: 95,  # light thunderstorms
    7103: 96,  # thunderstorms with hail
    7104: 95,  # heavy thunderstorms
    7105: 96,  # thunderstorms with heavy hail
    7106: 99,  # thunderstorms with very heavy hail
    7107: 95,  # light thunderstorms with rain
    7108: 96,  # light thunderstorms with hail
    7109: 95,  # thunderstorms with light rain
    7110: 96,  # thunderstorms with hail
    7111: 95,  # heavy thunderstorms with rain
    7112: 96,  # heavy thunderstorms with hail
    7113: 95,  # thunderstorms with heavy rain
    7114: 96,  # thunderstorms with heavy hail
    7115: 95,  # light thunderstorms with snow
    7116: 95,  # thunderstorms with snow
    7117: 95,  # heavy thunderstorms with snow
    8000: 99,  # tornado
}

_TOMORROW_STRINGS: dict[str, int] = {
    "clear": 0,
    "mostly clear": 1,
    "partly cloudy": 2,
    "mostly cloudy": 3,
    "cloudy": 3,
    "overcast": 3,
    "fog": 45,
    "light fog": 45,
    "drizzle": 51,
    "rain": 63,
    "light rain": 61,
    "heavy rain": 65,
    "very heavy rain": 65,
    "freezing drizzle": 66,
    "light freezing drizzle": 66,
    "freezing rain": 67,
    "heavy freezing rain": 67,
    "snow": 73,
    "light snow": 71,
    "heavy snow": 75,
    "snow showers": 85,
    "heavy snow showers": 86,
    "flurries": 77,
    "ice pellets": 77,
    "light ice pellets": 77,
    "thunderstorm": 95,
    "thunderstorms": 95,
    "thunderstorm with hail": 96,
    "hail": 96,
    "tornado": 99,
}

# Repli par famille de milliers (codes v2 non listés explicitement).
_FAMILY_FALLBACK: dict[int, int] = {
    1: 3,    # ciel
    2: 45,   # brouillard
    4: 63,   # pluie / bruine
    5: 73,   # neige
    6: 67,   # verglas / grésil
    7: 95,   # orages
    8: 99,   # phénomènes sévères
}


def to_wmo(code: object) -> int:
    """Code Tomorrow.io (entier ou nom) → code WMO équivalent."""
    if code is None:
        return 3
    if isinstance(code, str):
        key = code.strip().lower().replace("_", " ").replace("-", " ")
        if key in _TOMORROW_STRINGS:
            return _TOMORROW_STRINGS[key]
        try:
            code = int(code)
        except ValueError:
            return 3
    try:
        c = int(code)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 3
    if c in TOMORROW_TO_WMO:
        return TOMORROW_TO_WMO[c]
    return _FAMILY_FALLBACK.get(c // 1000, 3)
