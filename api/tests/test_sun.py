from datetime import date

from app.sun import sun_times

LAT, LON, TZ = 46.80034, 6.74249, "Europe/Zurich"


def _minutes(iso: str) -> int:
    if len(iso) == 5:  # format "HH:MM"
        h, m = iso.split(":")
    else:  # format ISO complet "YYYY-MM-DDTHH:MM"
        h, m = iso[11:13], iso[14:16]
    return int(h) * 60 + int(m)


def _close(iso: str, hhmm: str, tolerance: int = 8) -> bool:
    return abs(_minutes(iso) - _minutes(hhmm)) <= tolerance


def test_sunrise_sunset_yvonand_novembre():
    # Référence Open-Meteo : lever 07:53, coucher 16:48 (heure locale)
    rise, set_ = sun_times(date(2026, 11, 28), LAT, LON, TZ)
    assert rise is not None and set_ is not None
    assert rise.startswith("2026-11-28T")
    assert _close(rise, "07:53"), rise
    assert _close(set_, "16:48"), set_


def test_solstice_eté():
    rise, set_ = sun_times(date(2026, 6, 21), LAT, LON, TZ)
    assert rise is not None and set_ is not None
    assert rise.startswith("2026-06-21T")
    assert 5 * 60 + 30 <= _minutes(rise) <= 6 * 60 + 10, rise
    assert 21 * 60 + 20 <= _minutes(set_) <= 21 * 60 + 55, set_
