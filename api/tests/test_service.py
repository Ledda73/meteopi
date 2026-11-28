import asyncio
from pathlib import Path

from app.config import Settings
from app.providers.base import FetchResult, ProviderError
from app.schemas import Current, DayPoint, HourPoint
from app.weather import WeatherService


def make_settings(cache_ttl: int = 60) -> Settings:
    return Settings(
        place="Yvonand, Suisse",
        lat=46.80034,
        lon=6.74249,
        tz="Europe/Zurich",
        provider="open-meteo",
        tomorrow_api_key="",
        cache_ttl=cache_ttl,
        port=8000,
        web_dist=Path("/tmp"),
    )


def fake_result() -> FetchResult:
    return FetchResult(
        current=Current(time="2026-11-28T12:00", temp=5.0, weather_code=2),
        hourly=[HourPoint(time="2026-11-28T12:00", temp=5.0, weather_code=2)],
        daily=[DayPoint(date="2026-11-28", weather_code=2, temp_max=6.0, temp_min=1.0)],
    )


class DummyProvider:
    name = "dummy"

    def __init__(self) -> None:
        self.calls = 0
        self.fail = False

    async def fetch(self, client, *, lat, lon, tz, place, forecast_days=6):
        self.calls += 1
        if self.fail:
            raise ProviderError("panne simulée")
        return fake_result()


def with_dummy(ttl: int = 60) -> tuple[WeatherService, DummyProvider]:
    service = WeatherService(make_settings(cache_ttl=ttl))
    dummy = DummyProvider()
    service.provider = dummy
    return service, dummy


def test_cache_evite_les_appels_doublons():
    async def scenario():
        service, dummy = with_dummy()
        try:
            first = await service.get()
            second = await service.get()
            assert dummy.calls == 1
            assert first.from_cache is False
            assert second.from_cache is True
            assert second.provider == "dummy"
            assert second.current.temp == 5.0
        finally:
            await service.aclose()

    asyncio.run(scenario())


def test_refresh_force_un_nouvel_appel():
    async def scenario():
        service, dummy = with_dummy()
        try:
            await service.get()
            await service.get(force=True)
            assert dummy.calls == 2
        finally:
            await service.aclose()

    asyncio.run(scenario())


def test_repli_sur_le_cache_en_cas_de_panne():
    async def scenario():
        service, dummy = with_dummy()
        try:
            await service.get()
            dummy.fail = True
            payload = await service.get(force=True)
            assert payload.from_cache is True
            assert payload.current.temp == 5.0
        finally:
            await service.aclose()

    asyncio.run(scenario())


def test_config_invalide_ne_crash_pas_le_service():
    """METEO_PROVIDER=tomorrow.io sans clé → le service démarre, get() explique."""
    service = WeatherService(
        Settings(
            place="Yvonand", lat=46.8, lon=6.74, tz="Europe/Zurich",
            provider="tomorrow.io", tomorrow_api_key="", cache_ttl=60,
            port=8000, web_dist=Path("/tmp"),
        )
    )
    try:
        assert service.provider is None
        assert "TOMORROW_IO_API_KEY" in (service.config_error or "")

        async def scenario():
            try:
                await service.get()
                raise AssertionError("une ProviderError aurait dû être levée")
            except ProviderError as exc:
                assert "TOMORROW_IO_API_KEY" in str(exc)

        asyncio.run(scenario())
    finally:
        asyncio.run(service.aclose())


def test_premiere_erreur_sans_cache_remonte():
    async def scenario():
        service, dummy = with_dummy()
        try:
            dummy.fail = True
            try:
                await service.get()
                raise AssertionError("une ProviderError aurait dû être levée")
            except ProviderError:
                pass
        finally:
            await service.aclose()

    asyncio.run(scenario())
