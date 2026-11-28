"""Fabrique le fournisseur météo selon la configuration."""
from __future__ import annotations

from ..config import Settings
from .base import FetchResult, ProviderError, WeatherProvider
from .open_meteo import OpenMeteoProvider
from .tomorrow_io import TomorrowIoProvider

__all__ = ["FetchResult", "ProviderError", "WeatherProvider", "get_provider"]


def get_provider(settings: Settings) -> WeatherProvider:
    choice = (settings.provider or "auto").strip().lower()
    if choice in ("tomorrow", "tomorrow.io", "tomorrow-io", "tomorrowio"):
        if not settings.tomorrow_api_key:
            raise ProviderError(
                "METEO_PROVIDER=tomorrow.io mais TOMORROW_IO_API_KEY est vide. "
                "Ajoute ta clé dans .env ou repasse sur open-meteo."
            )
        return TomorrowIoProvider(settings.tomorrow_api_key)
    if choice == "auto":
        # Tomorrow.io dès qu'une clé est fournie, sinon Open-Meteo (sans clé).
        if settings.tomorrow_api_key:
            return TomorrowIoProvider(settings.tomorrow_api_key)
        return OpenMeteoProvider()
    if choice in ("open-meteo", "open_meteo", "openmeteo"):
        return OpenMeteoProvider()
    raise ProviderError(f"Fournisseur météo inconnu : {settings.provider!r} "
                        "(valeurs possibles : auto, open-meteo, tomorrow.io)")
