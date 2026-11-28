"""Formats de données normalisés, indépendants du fournisseur météo."""
from __future__ import annotations

from pydantic import BaseModel, Field


class Current(BaseModel):
    time: str
    temp: float | None = None
    feels_like: float | None = None
    humidity: int | None = None
    wind_speed: float | None = None      # km/h
    wind_gust: float | None = None       # km/h
    wind_direction: float | None = None  # degrés
    pressure: float | None = None        # hPa
    uv_index: float | None = None
    precipitation: float | None = None   # mm (cumul du jour)
    weather_code: int = 0                # code WMO
    is_day: bool = True
    label: str = "Variable"              # libellé FR du code WMO
    icon: str = "cloudy"                 # clé d'icône côté frontend


class HourPoint(BaseModel):
    time: str
    temp: float | None = None
    weather_code: int = 0
    precip_probability: int | None = None


class DayPoint(BaseModel):
    date: str
    weather_code: int = 0
    temp_max: float | None = None
    temp_min: float | None = None
    sunrise: str | None = None
    sunset: str | None = None
    uv_max: float | None = None
    precip_probability: int | None = None
    precip_sum: float | None = None
    wind_max: float | None = None
    label: str = "Variable"
    icon: str = "cloudy"


class WeatherPayload(BaseModel):
    place: str
    lat: float
    lon: float
    tz: str = "Europe/Zurich"
    provider: str
    fetched_at: str
    from_cache: bool = False
    age_seconds: int = 0
    units: dict = Field(default_factory=lambda: {"temperature": "°C", "wind": "km/h", "precipitation": "mm"})
    current: Current
    hourly: list[HourPoint]
    daily: list[DayPoint]
