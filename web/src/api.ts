// Types du payload MétéoPi (miroir de api/app/schemas.py) + appel réseau.

export interface Current {
  time: string;
  temp: number | null;
  feels_like: number | null;
  humidity: number | null;
  wind_speed: number | null;
  wind_gust: number | null;
  wind_direction: number | null;
  pressure: number | null;
  uv_index: number | null;
  precipitation: number | null;
  weather_code: number;
  is_day: boolean;
  label: string;
  icon: string;
}

export interface HourPoint {
  time: string; // "YYYY-MM-DDTHH:MM" en heure locale du lieu
  temp: number | null;
  weather_code: number;
  precip_probability: number | null;
}

export interface DayPoint {
  date: string; // "YYYY-MM-DD"
  weather_code: number;
  temp_max: number | null;
  temp_min: number | null;
  sunrise: string | null;
  sunset: string | null;
  uv_max: number | null;
  precip_probability: number | null;
  precip_sum: number | null;
  wind_max: number | null;
  label: string;
  icon: string;
}

export interface WeatherPayload {
  place: string;
  lat: number;
  lon: number;
  tz: string;
  provider: string;
  fetched_at: string;
  from_cache: boolean;
  age_seconds: number;
  units: Record<string, string>;
  current: Current;
  hourly: HourPoint[];
  daily: DayPoint[];
}

export async function fetchWeather(force = false): Promise<WeatherPayload> {
  const url = force ? "/api/weather?refresh=true" : "/api/weather";
  const resp = await fetch(url, { cache: "no-store" });
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const body = (await resp.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      /* réponse sans JSON */
    }
    throw new Error(detail);
  }
  return (await resp.json()) as WeatherPayload;
}
