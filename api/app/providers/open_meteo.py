"""Fournisseur Open-Meteo (gratuit, sans clé API)."""
from __future__ import annotations

import httpx

from ..schemas import Current, DayPoint, HourPoint
from ..wmo import describe
from .base import FetchResult, ProviderError, WeatherProvider

API_URL = "https://api.open-meteo.com/v1/forecast"

_CURRENT_FIELDS = [
    "temperature_2m",
    "relative_humidity_2m",
    "apparent_temperature",
    "is_day",
    "precipitation",
    "weather_code",
    "surface_pressure",
    "wind_speed_10m",
    "wind_direction_10m",
    "wind_gusts_10m",
    "uv_index",
]

_DAILY_FIELDS = [
    "weather_code",
    "temperature_2m_max",
    "temperature_2m_min",
    "sunrise",
    "sunset",
    "uv_index_max",
    "precipitation_probability_max",
    "precipitation_sum",
    "wind_speed_10m_max",
]


def _col(data: dict, key: str, length: int) -> list:
    return data.get(key) or [None] * length


class OpenMeteoProvider(WeatherProvider):
    name = "open-meteo"

    async def fetch(
        self,
        client: httpx.AsyncClient,
        *,
        lat: float,
        lon: float,
        tz: str,
        place: str,
        forecast_days: int = 6,
    ) -> FetchResult:
        params = {
            "latitude": lat,
            "longitude": lon,
            "current": ",".join(_CURRENT_FIELDS),
            "hourly": "temperature_2m,weather_code,precipitation_probability",
            "daily": ",".join(_DAILY_FIELDS),
            "timezone": tz,
            "forecast_days": forecast_days,
            "wind_speed_unit": "kmh",
        }
        resp = await client.get(API_URL, params=params)
        if resp.status_code != 200:
            raise ProviderError(f"Open-Meteo a répondu HTTP {resp.status_code}")
        data = resp.json()
        if data.get("error"):
            raise ProviderError(f"Open-Meteo : {data.get('reason', 'erreur inconnue')}")

        cur = data["current"]
        current = Current(
            time=cur["time"],
            temp=cur.get("temperature_2m"),
            feels_like=cur.get("apparent_temperature"),
            humidity=cur.get("relative_humidity_2m"),
            wind_speed=cur.get("wind_speed_10m"),
            wind_gust=cur.get("wind_gusts_10m"),
            wind_direction=cur.get("wind_direction_10m"),
            pressure=cur.get("surface_pressure"),
            uv_index=cur.get("uv_index"),
            precipitation=cur.get("precipitation"),
            weather_code=int(cur.get("weather_code") or 0),
            is_day=bool(cur.get("is_day", 1)),
        )
        current.label, current.icon = describe(current.weather_code)

        h = data["hourly"]
        n_h = len(h["time"])
        hourly = [
            HourPoint(
                time=h["time"][i],
                temp=h["temperature_2m"][i],
                weather_code=int(h["weather_code"][i] or 0),
                precip_probability=_col(h, "precipitation_probability", n_h)[i],
            )
            for i in range(n_h)
        ]

        d = data["daily"]
        n_d = len(d["time"])
        daily = [
            DayPoint(
                date=d["time"][i],
                weather_code=int(d["weather_code"][i] or 0),
                temp_max=d["temperature_2m_max"][i],
                temp_min=d["temperature_2m_min"][i],
                sunrise=_col(d, "sunrise", n_d)[i],
                sunset=_col(d, "sunset", n_d)[i],
                uv_max=_col(d, "uv_index_max", n_d)[i],
                precip_probability=_col(d, "precipitation_probability_max", n_d)[i],
                precip_sum=_col(d, "precipitation_sum", n_d)[i],
                wind_max=_col(d, "wind_speed_10m_max", n_d)[i],
            )
            for i in range(n_d)
        ]
        for day in daily:
            day.label, day.icon = describe(day.weather_code)
        return FetchResult(current=current, hourly=hourly, daily=daily)
