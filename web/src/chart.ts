// Graphique horaire maison : courbe de température + barres de probabilité
// de précipitations. Léger, sans dépendance, net sur un petit écran 800×480.

import type { HourPoint } from "./api";

export function renderChart(svg: SVGSVGElement, pts: HourPoint[], nowKey: string): void {
  const w = svg.clientWidth || 700;
  const h = svg.clientHeight || 100;
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);

  const temps = pts.map((p) => p.temp).filter((t): t is number => t != null);
  if (pts.length < 2 || temps.length < 2) {
    svg.innerHTML = `<text class="empty" x="${(w / 2).toFixed(0)}" y="${(h / 2).toFixed(0)}" text-anchor="middle">Pas d\u2019heures disponibles pour ce jour</text>`;
    return;
  }

  const padT = 16;
  const padB = 16;
  const padX = 10;
  let mn = Math.min(...temps);
  let mx = Math.max(...temps);
  if (mx - mn < 3) {
    const mid = (mx + mn) / 2;
    mn = mid - 1.5;
    mx = mid + 1.5;
  }

  const n = pts.length;
  const X = (i: number): number => padX + (i * (w - 2 * padX)) / (n - 1);
  const Y = (t: number): number => padT + (1 - (t - mn) / (mx - mn)) * (h - padT - padB);

  const coords: Array<[number, number]> = [];
  pts.forEach((p, i) => {
    if (p.temp != null) coords.push([X(i), Y(p.temp)]);
  });
  const line = coords.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join("");
  const first = coords[0]!;
  const last = coords[coords.length - 1]!;
  const area = `${line}L${last[0].toFixed(1)} ${(h - padB).toFixed(1)}L${first[0].toFixed(1)} ${(h - padB).toFixed(1)}Z`;

  const bw = Math.max(2, ((w - 2 * padX) / n) * 0.55);
  const bars = pts
    .map((p, i) => {
      const pr = p.precip_probability ?? 0;
      if (pr <= 0) return "";
      const bh = (pr / 100) * (h - padT - padB) * 0.5;
      return `<rect class="bar" x="${(X(i) - bw / 2).toFixed(1)}" y="${(h - padB - bh).toFixed(1)}" width="${bw.toFixed(1)}" height="${bh.toFixed(1)}" rx="1.5"/>`;
    })
    .join("");

  const labels = pts
    .map((p, i) =>
      i % 3 === 0 || i === n - 1
        ? `<text class="lbl" x="${X(i).toFixed(1)}" y="${h - 3}" text-anchor="middle">${p.time.slice(11, 13)}h</text>`
        : "",
    )
    .join("");

  const extremum = (t: number, above: boolean): string => {
    const i = pts.findIndex((p) => p.temp === t);
    if (i < 0) return "";
    const x = Math.min(w - 16, Math.max(14, X(i)));
    const y = Y(t) + (above ? -6 : 11);
    return `<text class="ext" x="${x.toFixed(1)}" y="${y.toFixed(1)}" text-anchor="middle">${Math.round(t)}\u00b0</text>`;
  };

  // Marqueur "maintenant" : entre la dernière heure passée et la suivante.
  let marker = "";
  let nowIdx = -1;
  pts.forEach((p, i) => {
    if (p.time < nowKey) nowIdx = i;
  });
  if (nowIdx >= 0 && nowIdx < n - 1) {
    const x = (X(nowIdx) + X(nowIdx + 1)) / 2;
    marker = `<line class="now-line" x1="${x.toFixed(1)}" y1="${padT - 6}" x2="${x.toFixed(1)}" y2="${h - padB}"/>`;
  }

  svg.innerHTML =
    `<defs><linearGradient id="tg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#7dd3fc" stop-opacity="0.30"/>
      <stop offset="1" stop-color="#7dd3fc" stop-opacity="0.02"/>
    </linearGradient></defs>` +
    bars +
    `<path d="${area}" fill="url(#tg)"/>` +
    `<path d="${line}" class="tline"/>` +
    labels +
    extremum(mx, true) +
    extremum(mn, false) +
    marker;
}
