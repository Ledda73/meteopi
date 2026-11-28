#!/usr/bin/env bash
# Installe MétéoPi en mode kiosque sur Raspberry Pi OS (Bullseye/Bookworm).
#
# ⚠️ À lancer AVEC sudo, depuis la session de l'utilisateur qui aura
#    l'écran graphique (celui configuré en login auto) :
#        sudo -E ./kiosk/install-kiosk.sh
#
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Avec sudo, SUDO_USER donne l'utilisateur réel (le kiosque tourne sous lui).
RUN_USER="${SUDO_USER:-$(id -un)}"
RUN_HOME="$(getent passwd "$RUN_USER" | cut -d: -f6)"

info() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }

if [ "$(id -u)" -ne 0 ]; then
  echo "Ce script a besoin de sudo : sudo -E ./kiosk/install-kiosk.sh" >&2
  exit 1
fi

info "Paquets système (chromium, unclutter, outils X)"
apt-get update -y
apt-get install -y --no-install-recommends \
  unclutter x11-xserver-utils x11-utils fonts-liberation fonts-dejavu-core
if ! command -v chromium >/dev/null 2>&1 && ! command -v chromium-browser >/dev/null 2>&1; then
  apt-get install -y chromium || apt-get install -y chromium-browser
fi

info "uv (gestionnaire Python)"
if ! su "$RUN_USER" -c 'command -v uv' >/dev/null 2>&1; then
  su "$RUN_USER" -c 'curl -LsSf https://astral.sh/uv/install.sh | sh'
fi

info "pnpm (gestionnaire Node)"
if ! su "$RUN_USER" -c 'command -v pnpm' >/dev/null 2>&1; then
  su "$RUN_USER" -c 'corepack enable' 2>/dev/null || npm install -g pnpm
fi

info "Dépendances Python + build du frontend"
su "$RUN_USER" -c "cd '$REPO/api' && uv sync"
su "$RUN_USER" -c "cd '$REPO/web' && pnpm install && pnpm build"

info "Service système : API (démarré au boot, réseau attendu)"
sed -e "s#__INSTALL_DIR__#$REPO#g" -e "s#__USER__#$RUN_USER#g" \
  "$REPO/kiosk/weather-api.service" > /etc/systemd/system/weather-api.service
systemctl daemon-reload
systemctl enable --now weather-api

info "Service utilisateur : kiosque Chromium"
mkdir -p "$RUN_HOME/.config/systemd/user"
sed "s#__INSTALL_DIR__#$REPO#g" \
  "$REPO/kiosk/weather-kiosk.service" > "$RUN_HOME/.config/systemd/user/weather-kiosk.service"
chown -R "$RUN_USER:$RUN_USER" "$RUN_HOME/.config/systemd/user"
loginctl enable-linger "$RUN_USER" 2>/dev/null || true
su "$RUN_USER" -c 'systemctl --user daemon-reload && systemctl --user enable weather-kiosk.service'
# Démarre tout de suite si une session graphique est déjà ouverte.
su "$RUN_USER" -c 'systemctl --user start weather-kiosk.service' 2>/dev/null || true

info "Installation terminée ✔"
cat <<EOF

À faire en plus (recommandé) :
  1. Login auto graphique :  sudo raspi-config
       → System Options → Boot / Auto Login → Desktop Autologin
  2. Empêcher la veille console (tty) :
       sudo nano /boot/firmware/cmdline.txt   # ou /boot/cmdline.txt
       → ajouter "consoleblank=0" (même ligne, à la fin) puis reboot
  3. Écran tactile : rotation et calibration via raspi-config (Display Options)
       ou /usr/share/X11/xorg.conf.d/ (calibreuse "libinput").

Commandes utiles :
  journalctl -u weather-api -f          # logs de l'API
  systemctl --user status weather-kiosk # état du kiosque (en tant que $RUN_USER)
  sudo systemctl restart weather-api
EOF
