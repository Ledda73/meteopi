from app.tomorrow_codes import to_wmo
from app.wmo import DEFAULT, describe


def test_describe_known_codes():
    assert describe(0) == ("Ciel dégagé", "clear")
    assert describe(95)[1] == "tstorm"
    assert describe(61)[1] == "rain-light"


def test_describe_fallback():
    assert describe(None) == DEFAULT
    assert describe(12345) == DEFAULT


def test_tomorrow_exact_codes():
    assert to_wmo(1000) == 0        # clear
    assert to_wmo(1102) == 2        # partly cloudy
    assert to_wmo(4205) == 67       # freezing rain
    assert to_wmo(5102) == 75       # heavy snow
    assert to_wmo(7000) == 95       # thunderstorm


def test_tomorrow_string_names():
    assert to_wmo("partly_cloudy") == 2
    assert to_wmo("Heavy Snow") == 75
    assert to_wmo("clear") == 0


def test_tomorrow_family_fallback():
    assert to_wmo(7500) == 95   # famille orages
    assert to_wmo(5200) == 73   # famille neige
    assert to_wmo(None) == 3    # repli couvert
    assert to_wmo(999999) == 3
