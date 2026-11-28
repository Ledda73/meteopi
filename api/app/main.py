"""MétéoPi — API FastAPI : météo + serveur du frontend buildé."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from .config import Settings
from .providers import ProviderError
from .weather import WeatherService

_MISSING_BUILD = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><title>MétéoPi</title>
<style>body{font-family:system-ui;background:#0a1120;color:#e9f0fc;display:grid;
place-items:center;height:100vh;margin:0}code{background:#1c2b45;padding:.15em .4em;
border-radius:.3em}pre{background:#1c2b45;padding:1em;border-radius:.6em}</style></head>
<body><div><h1>🌦️ MétéoPi</h1><p>Frontend pas encore compilé.</p>
<pre>cd web
pnpm install
pnpm build</pre>
<p>API dispo : <code>/api/weather</code> et <code>/api/health</code></p></div></body></html>"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings.from_env()
    service = WeatherService(settings)
    app.state.settings = settings
    app.state.weather = service
    try:
        yield
    finally:
        await service.aclose()


app = FastAPI(title="MétéoPi", lifespan=lifespan)


@app.get("/api/health")
async def health(request: Request) -> dict:
    settings: Settings = request.app.state.settings
    service: WeatherService = request.app.state.weather
    return {
        "status": "ok" if service.provider else "error",
        "provider": service.provider.name if service.provider else "none",
        "config_error": service.config_error,
        "place": settings.place,
        "tz": settings.tz,
        "cache_age_seconds": service.age_seconds(),
    }


@app.get("/api/weather")
async def weather(request: Request, refresh: bool = False):
    service: WeatherService = request.app.state.weather
    try:
        return await service.get(force=refresh)
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:  # réseau, JSON inattendu…
        raise HTTPException(status_code=502, detail="Météo temporairement indisponible") from exc


# Le frontend buildé (web/dist) est servi en dernier pour ne pas masquer /api.
_settings = Settings.from_env()
if (_settings.web_dist / "index.html").exists():
    app.mount("/", StaticFiles(directory=str(_settings.web_dist), html=True), name="frontend")
else:

    @app.get("/", response_class=HTMLResponse)
    async def missing_build() -> str:
        return _MISSING_BUILD
