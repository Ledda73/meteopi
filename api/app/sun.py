"""Calcul lever/coucher du soleil (équation de NOAA, précision ~1 min).

Indispensable pour le fournisseur Tomorrow.io dont l'API /v4/weather/forecast
ne renvoie pas les horaires solaires dans les timelines standard.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

_SUNRISE_ANGLE = math.radians(-0.833)  # réfraction + demi diamètre solaire


def _solar_terms(day: date, lat: float, lon: float):
    n = math.ceil(_julian(day) - 2451545.0 + 0.0008)
    j_star = n - lon / 360.0
    m = (357.5291 + 0.98560028 * j_star) % 360.0
    c = 1.9148 * math.sin(math.radians(m)) + 0.02 * math.sin(math.radians(2 * m)) + 0.0003 * math.sin(math.radians(3 * m))
    lam = (m + c + 180.0 + 102.9372) % 360.0
    j_transit = 2451545.0 + j_star + 0.0053 * math.sin(math.radians(m)) - 0.0069 * math.sin(math.radians(2 * lam))
    decl = math.asin(math.sin(math.radians(lam)) * math.sin(math.radians(23.44)))
    cos_w = (math.sin(_SUNRISE_ANGLE) - math.sin(math.radians(lat)) * math.sin(decl)) / (
        math.cos(math.radians(lat)) * math.cos(decl)
    )
    if cos_w > 1.0 or cos_w < -1.0:
        return None  # jour ou nuit polaire
    w = math.degrees(math.acos(cos_w))
    j_rise = j_transit - w / 360.0
    j_set = j_transit + w / 360.0
    return j_rise, j_set


def _julian(day: date) -> float:
    y, m = day.year, day.month
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + a // 4
    return math.floor(365.25 * (y + 4716)) + math.floor(30.6001 * (m + 1)) + day.day + b - 1524.5


def _jday_to_datetime(j: float, tz: ZoneInfo) -> datetime:
    unix = (j - 2440587.5) * 86400.0
    return datetime.fromtimestamp(unix, tz=timezone.utc).astimezone(tz)


def sun_times(day: date, lat: float, lon: float, tz_name: str) -> tuple[str, str] | tuple[None, None]:
    """(heure locale ISO du lever, heure locale ISO du coucher) pour `day`."""
    terms = _solar_terms(day, lat, lon)
    if terms is None:
        return None, None
    tz = ZoneInfo(tz_name)
    j_rise, j_set = terms
    # Le calcul est rattaché au midi solaire : on ramène chaque événement
    # dans la journée locale demandée.
    rise = _jday_to_datetime(j_rise, tz)
    if rise.date() < day:
        rise += timedelta(days=1)
    set_ = _jday_to_datetime(j_set, tz)
    if set_.date() < day:
        set_ += timedelta(days=1)
    return rise.strftime("%Y-%m-%dT%H:%M"), set_.strftime("%Y-%m-%dT%H:%M")
