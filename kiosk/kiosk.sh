#!/usr/bin/env bash
# Lance Chromium en mode kiosque plein écran pour MétéoPi.
# Conçu pour Raspberry Pi OS (Bullseye/Bookworm) sur écran tactile 800×480.
set -u

export DISPLAY="${DISPLAY:-:0}"
export XAUTHORITY="${XAUTHORITY:-$HOME/.Xauthority}"

URL="${DASH_URL:-http://127.0.0.1:8000/}"

# ── Écran toujours allumé (anti-veille X11) ────────────────────────────────
xset s off       2>/dev/null || true
xset -dpms       2>/dev/null || true
xset s noblank   2>/dev/null || true

# ── Curseur invisible dès la moindre inactivité ────────────────────────────
if command -v unclutter >/dev/null 2>&1; then
  pgrep -x unclutter >/dev/null 2>&1 || unclutter -idle 0.1 -root &
fi

# ── Trouver le binaire Chromium du système ─────────────────────────────────
CHROME=""
for c in chromium chromium-browser google-chrome; do
  if command -v "$c" >/dev/null 2>&1; then CHROME="$c"; break; fi
done
if [ -z "$CHROME" ]; then
  echo "meteo-pi kiosque : Chromium introuvable (sudo apt install chromium)." >&2
  exit 1
fi

# ── Boucle kiosque : Chromium meurt ? on le relance. ───────────────────────
while true; do
  "$CHROME" \
    --kiosk "$URL" \
    --user-data-dir="$HOME/.meteopi-kiosk" \
    --noerrdialogs \
    --disable-infobars \
    --disable-session-crashed-bubble \
    --disable-pinch \
    --overscroll-history-navigation=0 \
    --disable-features=TranslateUI,Translate \
    --touch-events=enabled \
    --start-maximized \
    --check-for-update-interval=31536000 \
    --disable-component-update
  sleep 3
done
