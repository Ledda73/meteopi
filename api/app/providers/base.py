"""Interface commune des fournisseurs météo."""
from __future__ import annotations

import abc
from dataclasses import dataclass

import httpx

from ..schemas import Current, DayPoint, HourPoint


class ProviderError(RuntimeError):
    """Erreur de récupération ou de format des données météo."""


@dataclass
class FetchResult:
    current: Current
    hourly: list[HourPoint]
    daily: list[DayPoint]


class WeatherProvider(abc.ABC):
    name: str = "?"

    @abc.abstractmethod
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
        ...
