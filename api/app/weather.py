"""Service météo : cache en mémoire + repli sur dernières données connues."""
from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone

import httpx

from .config import Settings
from .providers import FetchResult, ProviderError, WeatherProvider, get_provider
from .schemas import WeatherPayload


class WeatherService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.provider: WeatherProvider | None = None
        self.config_error: str | None = None
        try:
            self.provider = get_provider(settings)
        except ProviderError as exc:
            # Ex. METEO_PROVIDER=tomorrow.io sans clé : l'API doit quand même
            # démarrer, /api/weather renverra une erreur explicite.
            self.config_error = str(exc)
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=8.0))
        self._lock = asyncio.Lock()
        self._result: FetchResult | None = None
        self._fetched_at: float = 0.0
        self._wall_fetched_at: float = 0.0

    # ------------------------------------------------------------------ util
    def age_seconds(self) -> int | None:
        if self._result is None:
            return None
        return max(0, int(time.monotonic() - self._fetched_at))

    def _fresh(self) -> bool:
        return self._result is not None and (time.monotonic() - self._fetched_at) < self.settings.cache_ttl

    def _payload(self, *, from_cache: bool) -> WeatherPayload:
        assert self._result is not None
        fetched_at = datetime.fromtimestamp(self._wall_fetched_at, tz=timezone.utc).isoformat(timespec="seconds")
        return WeatherPayload(
            place=self.settings.place,
            lat=self.settings.lat,
            lon=self.settings.lon,
            tz=self.settings.tz,
            provider=self.provider.name if self.provider else "none",
            fetched_at=fetched_at,
            from_cache=from_cache,
            age_seconds=self.age_seconds() or 0,
            current=self._result.current,
            hourly=self._result.hourly,
            daily=self._result.daily,
        )

    # ----------------------------------------------------------------- fetch
    async def get(self, force: bool = False) -> WeatherPayload:
        if self.provider is None:
            raise ProviderError(self.config_error or "Fournisseur météo non configuré")
        if not force and self._fresh():
            return self._payload(from_cache=True)
        async with self._lock:
            # Double contrôle : une autre tâche vient peut-être d'actualiser.
            if not force and self._fresh():
                return self._payload(from_cache=True)
            try:
                result = await self.provider.fetch(
                    self._client,
                    lat=self.settings.lat,
                    lon=self.settings.lon,
                    tz=self.settings.tz,
                    place=self.settings.place,
                )
            except Exception:
                if self._result is not None:
                    # On garde l'ancien payload : le dashboard reste vivant.
                    return self._payload(from_cache=True)
                raise
            self._result = result
            self._fetched_at = time.monotonic()
            self._wall_fetched_at = time.time()
            return self._payload(from_cache=False)

    async def aclose(self) -> None:
        await self._client.aclose()
