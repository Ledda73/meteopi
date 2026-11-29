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

# ── Exécuter une commande AS L'UTILISATEUR, avec un PATH qui voit ~/.local/bin ─
# `su` reconstruit PATH depuis /etc/login.defs (ENV_PATH) : ~/.local/bin en est
# absent, alors que uv et pnpm s'installent précisément là. Sans ce correctif,
# `uv sync` et `pnpm build` échouent en « command not found » juste après une
# installation pourtant réussie.
USER_PATH="$RUN_HOME/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
as_user() {
  su "$RUN_USER" -c "export PATH=\"$USER_PATH\"; export COREPACK_ENABLE_DOWNLOAD_PROMPT=0; $*"
}

info "Paquets système (chromium, unclutter, outils X)"
apt-get update -y
apt-get install -y --no-install-recommends \
  ca-certificates curl unclutter x11-xserver-utils x11-utils \
  fonts-liberation fonts-dejavu-core
if ! command -v chromium >/dev/null 2>&1 && ! command -v chromium-browser >/dev/null 2>&1; then
  apt-get install -y chromium || apt-get install -y chromium-browser
fi

info "uv (gestionnaire Python)"
if ! as_user 'command -v uv' >/dev/null 2>&1; then
  as_user 'curl -LsSf https://astral.sh/uv/install.sh | sh'
fi

info "Dépendances Python"
as_user "cd '$REPO/api' && uv sync"

# ── Frontend ────────────────────────────────────────────────────────────────
# Un kiosque n'a aucun besoin de Node si web/dist a été compilé ailleurs :
# c'est le chemin le plus sûr (et le plus rapide) sur un Raspberry Pi.
if [ -f "$REPO/web/dist/index.html" ]; then
  info "Frontend déjà compilé (web/dist) → ni Node ni pnpm sur cette machine"
else
  info "pnpm (gestionnaire Node)"
  if ! as_user 'command -v pnpm' >/dev/null 2>&1; then
    su "$RUN_USER" -c 'mkdir -p "$HOME/.local/bin"'

    # Bug classique : `corepack enable` crée ses shims dans le répertoire du
    # binaire corepack (/usr/bin sur Debian) → EACCES sous un utilisateur
    # simple. --install-directory le force dans ~/.local/bin.
    if as_user 'command -v corepack' >/dev/null 2>&1; then
      info "  via corepack, dans ~/.local/bin"
      as_user 'corepack enable pnpm --install-directory "$HOME/.local/bin"' || true
    fi

    # Build autonome pnpm : embarque son runtime Node, aucun prérequis.
    if ! as_user 'command -v pnpm' >/dev/null 2>&1; then
      info "  via l'installateur autonome pnpm"
      as_user 'export PNPM_HOME="$HOME/.local/bin"; curl -fsSL https://get.pnpm.io/install.sh | sh' || true
    fi

    # Dernier recours : npm, mais dans un préfixe personnel (jamais /usr/lib).
    if ! as_user 'command -v pnpm' >/dev/null 2>&1; then
      info "  via npm, dans un préfixe personnel"
      as_user 'export NPM_CONFIG_PREFIX="$HOME/.local"; npm install -g pnpm' || true
    fi
  fi

  # `command -v` ne suffit pas : un shim corepack peut être présent mais
  # incapable de télécharger sa version. On vérifie la version réelle.
  if ! as_user 'pnpm --version' >/dev/null 2>&1; then
    cat >&2 <<'EOF'
✗ pnpm reste inutilisable pour l'utilisateur du kiosque.

  A) À faire à la main, SANS sudo, puis relancer ce script :
       curl -fsSL https://get.pnpm.io/install.sh | sh
       export PNPM_HOME="$HOME/.local/bin" PATH="$HOME/.local/bin:$PATH"
       pnpm --version

  B) Ou supprimer Node du tableau : compiler le frontend sur le poste
     de dev (make build) et livrer web/dist dans le paquet. Ce script
     détecte web/dist et ne demande plus ni Node ni pnpm.
EOF
    exit 1
  fi

  info "Build du frontend"
  as_user "cd '$REPO/web' && pnpm install && pnpm build"
fi

info "Droits des scripts"
# Un dépôt déposé par rsync/SFTP, une copie depuis une clé USB, un clone au
# umask capricieux : le bit exécutable se perd plus souvent qu'on ne le croit.
# systemd ne rattrape pas ça — ExecStart échoue en 203/EXEC, l'unité part en
# « failed » et l'écran reste sur « 127.0.0.1 a refusé de se connecter ».
chmod +x "$REPO/kiosk/kiosk.sh" "$REPO/kiosk/doctor.sh" \
         "$REPO/kiosk/install-kiosk.sh" "$REPO/scripts/run-api.sh"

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

# Le kiosque est rattaché à default.target : il faut donc que le manager
# systemd de l'utilisateur tourne au boot, ce que seul « linger » garantit.
if loginctl enable-linger "$RUN_USER"; then
  info "  linger activé pour $RUN_USER (le kiosque démarre au boot)"
else
  echo "⚠️  n'a pas pu activer le linger. À faire à la main :" >&2
  echo "      sudo loginctl enable-linger $RUN_USER" >&2
fi

# disable avant enable : les [Install] ont changé (graphical-session.target →
# default.target). Sans ce nettoyage, l'ancien lien symbolique resterait en
# place et le kiosque redeviendrait otage de la session graphique.
su "$RUN_USER" -c 'systemctl --user daemon-reload
                   systemctl --user disable weather-kiosk.service 2>/dev/null || true
                   systemctl --user enable weather-kiosk.service'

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
  journalctl -u weather-api -f           # logs de l'API (service système)
  systemctl --user status weather-kiosk  # état du kiosque (en tant que $RUN_USER)
  journalctl --user -u weather-kiosk -f  # logs du kiosque : --user est OBLIGATOIRE,
                                         # c'est un service utilisateur ; sans
                                         # --user, journalctl répond « No entries »
  tail -f ~/.local/state/meteopi/kiosk.log   # même chose, dans un fichier
  ./kiosk/doctor.sh                      # diagnostic complet, avec verdict
  sudo systemctl restart weather-api
EOF
