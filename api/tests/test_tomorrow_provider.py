"""Parsing du fournisseur Tomorrow.io sur un fixture (aucun réseau)."""
import asyncio
import json

from app.providers.tomorrow_io import TomorrowIoProvider

FIXTURE = {
    "data": {
        "timelines": {
            "current": [
                {
                    "ts": "2026-11-28T11:00:00Z",
                    "values": {
                        "temperature": 6.2,
                        "temperatureApparent": 3.1,
                        "humidity": 78,
                        "windSpeed": 3.5,
                        "windGust": 8.2,
                        "windDirection": 315.0,
                        "pressure": 101300.0,
                        "uvIndex": 1.0,
                        "precipitation": 0.0,
                        "weatherCode": 1102,
                        "dayNight": "day",
                    },
                }
            ],
            "hourly": [
                {
                    "ts": "2026-11-28T11:00:00Z",
                    "values": {"temperature": 6.0, "weatherCode": 1102, "precipitationProbability": 0.12},
                },
                {
                    "ts": "2026-11-28T12:00:00Z",
                    "values": {"temperature": 6.5, "weatherCode": 4200, "precipitationProbability": 0.45},
                },
            ],
            "daily": [
                {
                    "ts": "2026-11-28",
                    "values": {
                        "weatherCodeFullDay": 1102,
                        "temperatureMax": 7.4,
                        "temperatureMin": 1.2,
                        "uvIndexMax": 1.4,
                        "precipitationProbabilityMax": 0.45,
                        "precipitationSum": 0.3,
                        "windSpeedMax": 9.1,
                    },
                }
            ],
        }
    }
}


class FakeResponse:
    status_code = 200

    def json(self):
        return json.loads(json.dumps(FIXTURE))


class FakeClient:
    async def get(self, url, params=None):
        self.params = params
        return FakeResponse()


def test_tomorrow_parsing():
    async def scenario():
        client = FakeClient()
        provider = TomorrowIoProvider("cle-factice")
        result = await provider.fetch(
            client, lat=46.80034, lon=6.74249, tz="Europe/Zurich", place="Yvonand"
        )

        # Unités converties + fuseau local (11:00Z → 12:00 CET)
        assert client.params["units"] == "metric"
        assert result.current.time == "2026-11-28T12:00"
        assert result.current.temp == 6.2
        assert result.current.feels_like == 3.1
        assert result.current.wind_speed == 12.6      # 3.5 m/s → km/h
        assert result.current.wind_gust == 29.5       # 8.2 m/s → km/h
        assert result.current.pressure == 1013.0      # Pa → hPa
        assert result.current.weather_code == 2       # 1102 → WMO partly cloudy
        assert result.current.label == "Partiellement nuageux"
        assert result.current.is_day is True

        assert result.hourly[0].time == "2026-11-28T12:00"
        assert result.hourly[1].precip_probability == 45   # 0.45 → 45 %
        assert result.hourly[1].weather_code == 61         # 4200 → pluie faible

        day = result.daily[0]
        assert day.date == "2026-11-28"
        assert day.temp_max == 7.4
        assert day.precip_probability == 45
        assert day.wind_max == 32.8                        # 9.1 m/s → km/h
        # Lever/coucher calculés localement (réf. Open-Meteo 07:53 / 16:48)
        assert day.sunrise is not None and day.sunrise.startswith("2026-11-28T07:")
        assert day.sunset is not None and day.sunset.startswith("2026-11-28T16:")
        assert day.icon == "partly-cloudy"

    asyncio.run(scenario())
