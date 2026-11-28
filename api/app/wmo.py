"""Codes météo WMO (OM-92) → libellés français + icônes."""
from __future__ import annotations

# code -> (libellé FR, nom d'icône)
WMO: dict[int, tuple[str, str]] = {
    0: ("Ciel dégagé", "clear"),
    1: ("Plutôt dégagé", "mainly-clear"),
    2: ("Partiellement nuageux", "partly-cloudy"),
    3: ("Couvert", "overcast"),
    45: ("Brouillard", "fog"),
    48: ("Brouillard givrant", "fog"),
    51: ("Bruine légère", "drizzle"),
    53: ("Bruine modérée", "drizzle"),
    55: ("Bruine dense", "drizzle"),
    56: ("Bruine verglaçante", "freezing-drizzle"),
    57: ("Bruine verglaçante dense", "freezing-drizzle"),
    61: ("Pluie faible", "rain-light"),
    63: ("Pluie modérée", "rain"),
    65: ("Forte pluie", "rain-heavy"),
    66: ("Pluie verglaçante", "freezing-rain"),
    67: ("Forte pluie verglaçante", "freezing-rain"),
    71: ("Neige faible", "snow-light"),
    73: ("Neige modérée", "snow"),
    75: ("Neige forte", "snow-heavy"),
    77: ("Grains de neige", "flurries"),
    80: ("Averses faibles", "rain-light"),
    81: ("Averses modérées", "rain"),
    82: ("Averses violentes", "rain-heavy"),
    85: ("Averses de neige faibles", "snow-light"),
    86: ("Averses de neige fortes", "snow-heavy"),
    95: ("Orage", "tstorm"),
    96: ("Orage avec grêle", "tstorm"),
    99: ("Orage violent avec grêle", "tstorm"),
}

DEFAULT = ("Variable", "cloudy")


def describe(code: int | None) -> tuple[str, str]:
    """Retourne (libellé, icône) pour un code WMO, avec repli sûr."""
    if code is None:
        return DEFAULT
    return WMO.get(int(code), DEFAULT)
