// Jeu d'icônes météo SVG en currentColor (aucune dépendance).
// Les clés correspondent aux `icon` renvoyés par le backend (app/wmo.py).

const SUN = `
  <g stroke="currentColor" stroke-width="3.2" stroke-linecap="round">
    <line x1="32" y1="5" x2="32" y2="12"/><line x1="32" y1="52" x2="32" y2="59"/>
    <line x1="5" y1="32" x2="12" y2="32"/><line x1="52" y1="32" x2="59" y2="32"/>
    <line x1="13" y1="13" x2="18" y2="18"/><line x1="46" y1="46" x2="51" y2="51"/>
    <line x1="51" y1="13" x2="46" y2="18"/><line x1="18" y1="46" x2="13" y2="51"/>
  </g>
  <circle cx="32" cy="32" r="12" fill="currentColor"/>`;

// Croissant de lune : un masque retire le disque "morsure".
const MOON = `
  <defs><mask id="moon-bite"><rect width="64" height="64" fill="white"/><circle cx="44" cy="19" r="17" fill="black"/></mask></defs>
  <circle cx="30" cy="34" r="18" fill="currentColor" mask="url(#moon-bite)"/>`;

const CLOUD = `
  <g fill="currentColor">
    <circle cx="24" cy="34" r="11"/><circle cx="38" cy="30" r="13"/>
    <rect x="13" y="34" width="38" height="13" rx="6.5"/>
  </g>`;

const CLOUD_BACK = `<g fill="currentColor" opacity="0.45" transform="translate(12,-7) scale(0.72)">${CLOUD}</g>`;
const WISP = `<g fill="currentColor" opacity="0.9" transform="translate(24,15) scale(0.58)">${CLOUD}</g>`;
const SMALL_SUN = `<g transform="translate(-4,-5) scale(0.72)">${SUN}</g>`;
const SMALL_MOON = `<g transform="translate(-6,-8) scale(0.66)">${MOON}</g>`;

const drops = (xs: number[], y1 = 51, len = 7): string =>
  `<g stroke="currentColor" stroke-width="3.4" stroke-linecap="round">${xs
    .map((x) => `<line x1="${x}" y1="${y1}" x2="${x - 3}" y2="${y1 + len}"/>`)
    .join("")}</g>`;

const dots = (xs: number[]): string =>
  `<g fill="currentColor">${xs.map((x) => `<circle cx="${x}" cy="53" r="2.2"/>`).join("")}</g>`;

const flake = (x: number, y: number, r = 4.5): string => {
  const dx = r * 0.866;
  const dy = r * 0.5;
  return `<g stroke="currentColor" stroke-width="2.6" stroke-linecap="round">
    <line x1="${x}" y1="${y - r}" x2="${x}" y2="${y + r}"/>
    <line x1="${x - dx}" y1="${y - dy}" x2="${x + dx}" y2="${y + dy}"/>
    <line x1="${x + dx}" y1="${y - dy}" x2="${x - dx}" y2="${y + dy}"/></g>`;
};

const FLAKES = flake(24, 53) + flake(34, 56) + flake(43, 52);
const BOLT = `<path d="M35 45l-7 10h4l-2.5 6.5 7.5-10h-4l3-6.5z" fill="currentColor"/>`;
const FOG_LINES = `<g stroke="currentColor" stroke-width="3.2" stroke-linecap="round">
  <line x1="16" y1="50" x2="48" y2="50"/><line x1="20" y1="56" x2="44" y2="56"/><line x1="24" y1="62" x2="40" y2="62"/></g>`;

export function iconSvg(key: string, isDay: boolean): string {
  const lum = isDay ? SUN : MOON;
  const smallLum = isDay ? SMALL_SUN : SMALL_MOON;
  const bodies: Record<string, string> = {
    clear: lum,
    "mainly-clear": `${smallLum}${WISP}`,
    "partly-cloudy": `${smallLum}${CLOUD}`,
    overcast: `${CLOUD_BACK}${CLOUD}`,
    cloudy: CLOUD,
    fog: `${CLOUD}${FOG_LINES}`,
    drizzle: `${CLOUD}${dots([24, 33, 42])}`,
    "freezing-drizzle": `${CLOUD}${dots([24, 42])}${flake(33, 54, 3.8)}`,
    "rain-light": `${CLOUD}${drops([27, 38])}`,
    rain: `${CLOUD}${drops([24, 33, 42])}`,
    "rain-heavy": `${CLOUD}${drops([20, 28, 36, 44])}`,
    "freezing-rain": `${CLOUD}${drops([25])}${flake(35, 54, 3.8)}${dots([44])}`,
    sleet: `${CLOUD}${drops([25])}${flake(35, 55, 4)}`,
    "snow-light": `${CLOUD}${flake(33, 54)}`,
    snow: `${CLOUD}${FLAKES}`,
    "snow-heavy": `${CLOUD}${flake(19, 52, 4)}${FLAKES}${flake(50, 54, 4)}`,
    flurries: `${CLOUD}${flake(28, 53, 3.5)}${flake(40, 55, 3.5)}`,
    tstorm: `${CLOUD}${BOLT}`,
    mixed: `${CLOUD}${dots([24, 42])}${flake(33, 55, 3.8)}`,
  };
  const body = bodies[key] ?? bodies["cloudy"]!;
  return `<svg class="wx ${key}${isDay ? "" : " night"}" viewBox="0 0 64 64" aria-hidden="true">${body}</svg>`;
}

export const PIN_SVG = `<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
  <path d="M12 2a7.5 7.5 0 0 0-7.5 7.5c0 5.2 6.2 11.6 6.7 12.1a1.1 1.1 0 0 0 1.6 0c.5-.5 6.7-6.9 6.7-12.1A7.5 7.5 0 0 0 12 2Zm0 10.2a2.8 2.8 0 1 1 0-5.6 2.8 2.8 0 0 1 0 5.6Z"/>
</svg>`;
