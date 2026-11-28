// MétéoPi — point d'entrée du dashboard tactile.

import "./styles.css";
import { fetchWeather, type DayPoint, type WeatherPayload } from "./api";
import { renderChart } from "./chart";
import { iconSvg, PIN_SVG } from "./icons";

const REFRESH_MS = 10 * 60 * 1000; // rafraîchissement auto toutes les 10 min
const RETRY_MS = 60 * 1000; // nouvelle tentative après erreur

let payload: WeatherPayload | null = null;
let selectedDay: string | null = null;
let timer: number | undefined;
let bannerTimer: number | undefined;

const $ = <T extends Element>(id: string): T => {
  const el = document.getElementById(id);
  if (!el) throw new Error(`élément #${id} manquant`);
  return el as unknown as T;
};

/* ── petits helpers ─────────────────────────────────────────────────────── */

const DIRS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSO", "SO", "OSO", "O", "ONO", "NO", "NNO"];
const windDir = (deg: number | null): string => (deg == null ? "" : DIRS[Math.round(deg / 22.5) % 16]);

const hhmm = (iso: string | null): string => (iso ? iso.slice(11, 16) : "–");

const round = (v: number | null): string => (v == null ? "–" : `${Math.round(v)}°`);

function uvLabel(uv: number): string {
  if (uv < 3) return "faible";
  if (uv < 6) return "modéré";
  if (uv < 8) return "élevé";
  if (uv < 11) return "très élevé";
  return "extrême";
}

function dayName(dateStr: string): string {
  const d = new Date(`${dateStr}T12:00:00Z`); // midi UTC : pas de décalage de jour
  return new Intl.DateTimeFormat("fr-FR", { timeZone: "UTC", weekday: "short" })
    .format(d)
    .replace(/\.$/, "");
}

/** Heure locale du lieu au format "YYYY-MM-DDTHH", comparable aux points horaires. */
function localNowKey(tz: string): string {
  const parts = new Intl.DateTimeFormat("fr-CH", {
    timeZone: tz,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(new Date());
  const g = (t: string): string => parts.find((p) => p.type === t)?.value ?? "00";
  const hh = g("hour") === "24" ? "00" : g("hour");
  return `${g("year")}-${g("month")}-${g("day")}T${hh}`;
}

function setMetric(name: string, val: string, sub: string): void {
  $(`m-${name}-val`).textContent = val;
  $(`m-${name}-sub`).textContent = sub;
}

/* ── rendu ──────────────────────────────────────────────────────────────── */

function render(): void {
  if (!payload) return;
  const p = payload;
  const c = p.current;

  $("place").textContent = p.place;
  $("provider").textContent = p.provider === "tomorrow.io" ? "Tomorrow.io" : "Open-Meteo";
  $("now-icon").innerHTML = iconSvg(c.icon, c.is_day);
  $("now-label").textContent = c.label;
  $("temp").textContent = round(c.temp);
  $("feels").textContent = `ressenti ${round(c.feels_like)}`;

  const today: DayPoint | undefined = p.daily[0];
  setMetric(
    "wind",
    `${Math.round(c.wind_speed ?? 0)} km/h`,
    [windDir(c.wind_direction), c.wind_gust != null ? `raf. ${Math.round(c.wind_gust)}` : ""].filter(Boolean).join(" · "),
  );
  setMetric("hum", `${Math.round(c.humidity ?? 0)} %`, "humidité relative");
  setMetric("pres", `${Math.round(c.pressure ?? 0)} hPa`, "pression au sol");
  setMetric("uv", `${Math.round(c.uv_index ?? 0)}`, `UV ${uvLabel(c.uv_index ?? 0)}`);
  setMetric(
    "prec",
    `${(c.precipitation ?? 0).toFixed(1)} mm/h`,
    today ? `jour : ${(today.precip_sum ?? 0).toFixed(1)} mm · risque ${today.precip_probability ?? 0} %` : "",
  );
  setMetric("sun", `${hhmm(today?.sunrise ?? null)} → ${hhmm(today?.sunset ?? null)}`, "lever → coucher");

  renderDays();
  drawChart();
}

function renderDays(): void {
  if (!payload) return;
  $("days").innerHTML = payload.daily
    .slice(0, 6)
    .map(
      (d) => `<button class="day${d.date === selectedDay ? " sel" : ""}" data-date="${d.date}" type="button" title="${d.label}">
        <span class="d">${dayName(d.date)}</span>
        <span class="ic">${iconSvg(d.icon, true)}</span>
        <span class="t"><b>${round(d.temp_max)}</b> ${round(d.temp_min)}</span>
      </button>`,
    )
    .join("");
}

function drawChart(): void {
  if (!payload) return;
  const day = selectedDay ?? payload.daily[0]?.date ?? "";
  const pts = payload.hourly.filter((hp) => hp.time.slice(0, 10) === day);
  renderChart($<SVGSVGElement>("chart"), pts, localNowKey(payload.tz));
}

/* ── bandeau d'état ─────────────────────────────────────────────────────── */

function showBanner(msg: string, kind: "error" | "stale"): void {
  const b = $("banner");
  b.textContent = msg;
  b.className = `banner ${kind}`;
  if (bannerTimer) clearTimeout(bannerTimer);
  bannerTimer = window.setTimeout(hideBanner, 8000);
}

function hideBanner(): void {
  $("banner").className = "banner hidden";
}

/* ── cycle de vie ───────────────────────────────────────────────────────── */

function scheduleNext(ms: number): void {
  if (timer) clearTimeout(timer);
  timer = window.setTimeout(() => void refresh(), ms);
}

async function refresh(force = false): Promise<void> {
  document.body.classList.add("loading");
  try {
    const p = await fetchWeather(force);
    payload = p;
    if (!selectedDay || !p.daily.some((d) => d.date === selectedDay)) {
      selectedDay = p.daily[0]?.date ?? null;
    }
    if (p.from_cache && p.age_seconds > 15 * 60) {
      showBanner(`Fournisseur indisponible — dernières données il y a ${Math.round(p.age_seconds / 60)} min`, "stale");
    } else {
      hideBanner();
    }
    render();
    scheduleNext(REFRESH_MS);
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    if (payload) {
      render();
      showBanner(`Actualisation impossible (${msg}) — données ${payload.fetched_at.slice(11, 16)} conservées`, "stale");
    } else {
      showBanner(`Météo indisponible : ${msg}`, "error");
    }
    scheduleNext(RETRY_MS);
  } finally {
    document.body.classList.remove("loading");
  }
}

function tick(): void {
  const tz = payload?.tz;
  const now = new Date();
  $("clock").textContent = new Intl.DateTimeFormat("fr-FR", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    timeZone: tz,
  }).format(now);
  $("date").textContent = new Intl.DateTimeFormat("fr-FR", {
    weekday: "long",
    day: "numeric",
    month: "long",
    timeZone: tz,
  }).format(now);
}

function boot(): void {
  $("pin").innerHTML = PIN_SVG;
  $("refresh").addEventListener("click", () => void refresh(true));
  $("days").addEventListener("click", (ev) => {
    const btn = (ev.target as HTMLElement).closest<HTMLElement>(".day");
    if (!btn?.dataset.date) return;
    selectedDay = btn.dataset.date;
    renderDays();
    drawChart();
  });
  window.addEventListener("resize", drawChart);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) void refresh();
  });
  tick();
  setInterval(tick, 1000);
  void refresh();
}

boot();
