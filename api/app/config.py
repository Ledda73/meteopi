from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

API_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = API_DIR.parent


def _load_env() -> None:
    for candidate in (ROOT_DIR / ".env", API_DIR / ".env"):
        if candidate.exists():
            load_dotenv(candidate, override=False)


@dataclass
class Settings:
    place: str
    lat: float
    lon: float
    tz: str
    provider: str  # auto | open-meteo | tomorrow.io
    tomorrow_api_key: str
    cache_ttl: int
    port: int
    web_dist: Path

    @classmethod
    def from_env(cls) -> "Settings":
        _load_env()
        return cls(
            place=os.getenv("METEO_PLACE", "Yvonand, Suisse"),
            lat=float(os.getenv("METEO_LAT", "46.80034")),
            lon=float(os.getenv("METEO_LON", "6.74249")),
            tz=os.getenv("METEO_TZ", "Europe/Zurich"),
            provider=(os.getenv("METEO_PROVIDER", "auto") or "auto").strip().lower(),
            tomorrow_api_key=(os.getenv("TOMORROW_IO_API_KEY", "") or "").strip(),
            cache_ttl=int(os.getenv("CACHE_TTL", "600")),
            port=int(os.getenv("PORT", "8000")),
            web_dist=Path(os.getenv("WEB_DIST", str(ROOT_DIR / "web" / "dist"))),
        )
