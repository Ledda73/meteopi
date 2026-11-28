"""Fournisseur Tomorrow.io (clé API requise).

Données renvoyées en unités métriques mais vent en m/s et pression en Pa ;
les horaires sont en UTC → conversion vers le fuseau local. L'API forecast
ne fournit pas les horaires solaires : on les calcule (app.sun).
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import httpx

from ..schemas import Current, DayPoint, HourPoint
from ..sun import sun_times
from ..tomorrow_codes import to_wmo
from ..wmo import describe
from .base import FetchResult, ProviderError, WeatherProvider

API_URL = "https://api.tomorrow.io/v4/weather/forecast"


def _local(ts: str, tz: ZoneInfo) -> str:
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(tz).strftime("%Y-%m-%dT%H:%M")


def _pct(value: object) -> int | None:
    """Tomorrow.io renvoie les probabilités en fraction 0..1."""
    if value is None:
        return None
    v = float(value)
    return round(v * 100) if v <= 1.0 else round(v)


class TomorrowIoProvider(WeatherProvider):
    name = "tomorrow.io"

    def __init__(self, api_key: str) -> None:
        if not api_key:
            raise ProviderError("Clé TOMORROW_IO_API_KEY manquante")
        self._api_key = api_key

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
            "location": f"{lat},{lon}",
            "timesteps": "current,hourly,daily",
            "units": "metric",
            "apikey": self._api_key,
        }
        resp = await client.get(API_URL, params=params)
        if resp.status_code in (401, 403):
            raise ProviderError("Clé API Tomorrow.io refusée (401/403) — vérifie TOMORROW_IO_API_KEY")
        if resp.status_code == 429:
            raise ProviderError("Quota Tomorrow.io dépassé (429)")
        if resp.status_code != 200:
            raise ProviderError(f"Tomorrow.io a répondu HTTP {resp.status_code}")
        body = resp.json()
        if body.get("error"):
            err = body["error"]
            raise ProviderError(f"Tomorrow.io : {err.get('message') or err.get('code', 'erreur inconnue')}")

        try:
            timelines = body["data"]["timelines"]
        except KeyError as exc:
            raise ProviderError("Réponse Tomorrow.io inattendue (data.timelines absente)") from exc

        zi = ZoneInfo(tz)

        cur_list = timelines.get("current") or []
        if not cur_list:
            raise ProviderError("Tomorrow.io n'a pas renvoyé de timeline 'current'")
        cv = cur_list[0].get("values", {})
        current = Current(
            time=_local(cur_list[0]["ts"], zi),
            temp=cv.get("temperature"),
            feels_like=cv.get("temperatureApparent"),
            humidity=round(cv["humidity"]) if cv.get("humidity") is not None else None,
            wind_speed=round(cv["windSpeed"] * 3.6, 1) if cv.get("windSpeed") is not None else None,
            wind_gust=round(cv["windGust"] * 3.6, 1) if cv.get("windGust") is not None else None,
            wind_direction=cv.get("windDirection"),
            pressure=round(cv["pressure"] / 100.0, 1) if cv.get("pressure") is not None else None,
            uv_index=cv.get("uvIndex"),
            precipitation=cv.get("precipitation"),
            weather_code=to_wmo(cv.get("weatherCode") or cv.get("weatherCodeFullDay")),
            is_day=(cv.get("dayNight") or "day") == "day",
        )
        current.label, current.icon = describe(current.weather_code)

        hourly = [
            HourPoint(
                time=_local(p["ts"], zi),
                temp=v.get("temperature"),
                weather_code=to_wmo(v.get("weatherCode")),
                precip_probability=_pct(v.get("precipitationProbability")),
            )
            for p in (timelines.get("hourly") or [])
            if (v := p.get("values")) is not None
        ]

        daily: list[DayPoint] = []
        for p in timelines.get("daily") or []:
            v = p.get("values") or {}
            day_str = str(p.get("ts", ""))[:10]
            try:
                day = date.fromisoformat(day_str)
            except ValueError:
                continue
            sunrise, sunset = sun_times(day, lat, lon, tz)
            daily.append(
                DayPoint(
                    date=day_str,
                    weather_code=to_wmo(v.get("weatherCodeFullDay") or v.get("weatherCode")),
                    temp_max=v.get("temperatureMax"),
                    temp_min=v.get("temperatureMin"),
                    sunrise=sunrise,
                    sunset=sunset,
                    uv_max=v.get("uvIndexMax"),
                    precip_probability=_pct(v.get("precipitationProbabilityMax")),
                    precip_sum=v.get("precipitationSum"),
                    wind_max=round(v["windSpeedMax"] * 3.6, 1) if v.get("windSpeedMax") is not None else None,
                )
            )

        if not daily:
            raise ProviderError("Tomorrow.io n'a pas renvoyé de timeline 'daily'")
        for day in daily:
            day.label, day.icon = describe(day.weather_code)
        return FetchResult(current=current, hourly=hourly, daily=daily[:forecast_days])
