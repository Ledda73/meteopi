#!/usr/bin/env bash
# doctor.sh — diagnostic du kiosque MétéoPi — lecture seule, rien n'est modifié.
#
#   ./kiosk/doctor.sh          en tant que utilisateur du kiosque
#   sudo ./kiosk/doctor.sh     ajoute les logs kernel (OOM) et les unités système
#
# Pourquoi ce script : à l'écran, deux pannes très différentes se ressemblent.
#   A. l'API ne répond plus   → Chromium affiche « 127.0.0.1 a refusé de se connecter »
#   B. le kiosque est mort    → plus personne ne recharge la page, l'écran est figé
# Le dashboard, lui, ne meurt jamais : il garde ses dernières données et
# réessaie toutes les 60 s. Une page d'erreur Chromium prouve donc qu'une
# NAVIGATION a eu lieu pendant que rien n'écoutait sur le port.
#
set -u

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_USER="${SUDO_USER:-$(id -un)}"
RUN_UID="$(id -u "$RUN_USER" 2>/dev/null || id -u)"
RUN_HOME="$(getent passwd "$RUN_USER" | cut -d: -f6)"
KIOSK_UNIT="${KIOSK_UNIT:-$RUN_HOME/.config/systemd/user/weather-kiosk.service}"
API_UNIT="${API_UNIT:-/etc/systemd/system/weather-api.service}"
ENV_FILE="${ENV_FILE:-$REPO/.env}"

env_get() { # env_get PORT [defaut] — lit .env sans l'exécuter
  local v=""
  [ -f "$ENV_FILE" ] && v="$(sed -n "s/^[[:space:]]*$1=//p" "$ENV_FILE" | tail -1)"
  v="${v%\"}"; v="${v#\"}"; v="${v%\'}"; v="${v#\'}"
  [ -n "$v" ] && printf '%s' "$v" || printf '%s' "${2:-}"
}

PORT="$(env_get PORT 8000)"
# Un PORT non numérique ne casse pas ce script — il n'y a pas d'arithmétique
# dessus — mais il fausse tous les contrôles de port l'un après l'autre, sans
# que personne ne pense à .env. On replie sur 8000 et on le dit (section 3).
# La longueur est vérifiée avant toute comparaison : « [ » déborde au-delà.
case "$PORT" in
  ''|*[!0-9]*) PORT_REJETE="$PORT"; PORT=8000 ;;
  *) if [ "${#PORT}" -gt 5 ] || [ "$PORT" -lt 1 ] || [ "$PORT" -gt 65535 ]; then
       PORT_REJETE="$PORT"; PORT=8000
     fi ;;
esac
DASH_URL="${DASH_URL:-http://127.0.0.1:${PORT}/}"
HEALTH_URL="${DASH_URL%/}/api/health"

# ── sortie ──────────────────────────────────────────────────────────────────
PASS=0; WARN=0; FAIL=0; FINDINGS=""
if [ -t 1 ]; then
  C_OK="$(printf '\033[32m')"; C_WARN="$(printf '\033[33m')"; C_BAD="$(printf '\033[31m')"
  C_H="$(printf '\033[1;36m')"; C_0="$(printf '\033[0m')"
else
  C_OK=""; C_WARN=""; C_BAD=""; C_H=""; C_0=""
fi
sec()  { printf '\n%s== %s%s\n' "$C_H" "$1" "$C_0"; }
ok()   { PASS=$((PASS+1)); printf '  %sOK %s %s\n' "$C_OK" "$C_0" "$1"; }
warn() { WARN=$((WARN+1)); printf '  %s!! %s %s\n' "$C_WARN" "$C_0" "$1"; }
bad()  { FAIL=$((FAIL+1)); FINDINGS="${FINDINGS}  - $1"$'\n'
         printf '  %sKO %s %s\n' "$C_BAD" "$C_0" "$1"; }
note() { printf '       %s\n' "$1"; }
have() { command -v "$1" >/dev/null 2>&1; }
out() { # out <commande…> : sortie sur une ligne, jamais fatal
  local s; s="$("$@" 2>&1 | head -6 | tr '\n' '|' | sed 's/|$//')"
  printf '%s' "${s:-(vide)}"
}
show() { # show <libellé> <commande…>
  local label="$1"; shift
  printf '       %-22s %s\n' "$label" "$(out "$@")"
}

# systemctl --user : joignable même sous sudo, en ciblant le bon utilisateur.
as_user() {
  if [ "$(id -u)" -eq 0 ] && [ "$RUN_USER" != "$(id -un)" ]; then
    su "$RUN_USER" -c "XDG_RUNTIME_DIR=/run/user/$RUN_UID \
DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$RUN_UID/bus $1"
  else
    bash -c "$1"
  fi
}
u_is()   { as_user "systemctl --user is-active $1 2>/dev/null" | head -1; }
u_en()   { as_user "systemctl --user is-enabled $1 2>/dev/null" | head -1; }
u_f()    { as_user "systemctl --user show $1 -p $2 --value 2>/dev/null" | head -1; }
s_is()   { have systemctl && systemctl is-active "$1" 2>/dev/null | head -1 || true; }
s_f()    { have systemctl && systemctl show "$1" -p "$2" --value 2>/dev/null | head -1 || true; }

printf 'MétéoPi doctor — %s — %s\n' "$(hostname 2>/dev/null || echo '?')" "$(date '+%Y-%m-%d %H:%M:%S')"
printf 'dépôt : %s\nutilisateur : %s\ncible du kiosque : %s\n' "$REPO" "$RUN_USER" "$DASH_URL"

# ── 1. Session graphique ────────────────────────────────────────────────────
sec "1. Session graphique"
show "OS" sh -c 'grep PRETTY_NAME /etc/os-release 2>/dev/null | cut -d\" -f2'
show "noyau" sh -c 'uname -srm'
show "session" sh -c 'echo "${XDG_SESSION_TYPE:-non défini}"'
show "DISPLAY" sh -c 'echo "${DISPLAY:-non défini}"'
show "Wayland" sh -c 'echo "${WAYLAND_DISPLAY:-non défini}"'
show "bureau" sh -c 'echo "${XDG_CURRENT_DESKTOP:-non défini}"'

if as_user 'systemctl --user is-system-running' >/dev/null 2>&1; then
  ok "manager systemd de l'utilisateur joignable ($(as_user 'systemctl --user is-system-running' 2>/dev/null))"
else
  bad "« systemctl --user » injoignable. Sans manager utilisateur, le kiosque ne peut ni démarrer ni être relancé."
  note "Test en SSH ? relance depuis le bureau, ou avec XDG_RUNTIME_DIR=/run/user/$(id -u)"
fi
if have loginctl; then
  LINGER="$(loginctl show-user "$RUN_USER" -p Linger 2>/dev/null | cut -d= -f2)"
  if [ "$LINGER" = "yes" ]; then
    ok "linger activé : le manager utilisateur démarre au boot, avant le login"
  else
    warn "linger = ${LINGER:-inconnu} : sans « loginctl enable-linger $RUN_USER », le kiosque attend une session ouverte"
  fi
fi
GST="$(u_is graphical-session.target)"
if [ "$GST" = "active" ]; then
  ok "graphical-session.target : actif"
else
  bad "graphical-session.target : ${GST:-injoignable}"
  note "Le kiosque était WantedBy/PartOf de cette cible. Jamais atteinte = pas de kiosque au boot ;"
  note "et PartOf propage l'arrêt : si la cible tombe, le kiosque meurt avec elle (d'où « dead »)."
fi

# La dalle de ce kiosque se pose à l'envers : kiosk.sh lui rend sa rotation à
# chaque tour de boucle. Le comparer ici sert les matins où l'écran est tête en
# bas avec un kiosque bien vivant — ou l'inverse : un écran correct rendu
# possible seulement parce que le firmware, pas X, fait la rotation.
case "${METEOPI_ECRAN_ROTATION:-}" in
  '')              ROTATION_VUEUE="$(env_get METEOPI_ECRAN_ROTATION inverted)" ;;
  *)               ROTATION_VUEUE="$METEOPI_ECRAN_ROTATION" ;;
esac
case "$ROTATION_VUEUE" in
  none)            ROTATION_VUEUE="normal" ;;
  normal|left|inverted|right) ;;
  *)               ROTATION_VUEUE="inverted" ;;
esac
if ! have xrandr; then
  note "xrandr absent : rotation de l'écran invisible ici (sudo apt install x11-xserver-utils)"
elif [ -z "${DISPLAY:-}" ]; then
  note "DISPLAY non défini : rien à lire sur la rotation (le kiosque, lui, vise :0)"
else
  # xrandr liste les rotations supportées en mettant la rotation EN COURS en
  # premier, entre parenthèses : on ne garde que ce premier mot.
  ROTATION_ETAT="$(xrandr --query 2>/dev/null | awk '/ connected/ && /\(/ { l=$0; sub(/.*\(/, "", l); sub(/ .*/, "", l); printf "%s%s=%s", SEP, $1, l; SEP=" " }')"
  if [ -z "$ROTATION_ETAT" ]; then
    note "aucune sortie d'écran connectée sur $DISPLAY ; le kiosque demande « $ROTATION_VUEUE »"
  else
    ROTATION_FAUSSE=""; ECRAN_FAUTIF=""
    for paire in $ROTATION_ETAT; do
      sortie="${paire%%=*}"; vue="${paire##*=}"
      if [ "$vue" != "$ROTATION_VUEUE" ]; then
        ROTATION_FAUSSE="${ROTATION_FAUSSE}${ROTATION_FAUSSE:+ }$sortie en $vue"
        [ -n "$ECRAN_FAUTIF" ] || ECRAN_FAUTIF="$sortie"
      fi
    done
    if [ -z "$ROTATION_FAUSSE" ]; then
      ok "écran dans le sens demandé ($ROTATION_ETAT)"
    else
      warn "écran à l'envers du souhaité : $ROTATION_FAUSSE, le kiosque veut « $ROTATION_VUEUE »"
      note "Kiosque vivant ? il corrige au tour suivant. Inactif : systemctl --user restart weather-kiosk"
      note "À la main : DISPLAY=:0 xrandr --output ${ECRAN_FAUTIF:-HDMI-1} --rotate $ROTATION_VUEUE"
      note "Si X refuse (panneau DSI) : display_hdmi_rotate=2 dans /boot/firmware/config.txt, puis redémarrer"
      note "Rotation faite DEUX FOIS (firmware + X) = écran droit devenu faux : garder un seul des deux"
    fi
  fi
fi

# ── 2. L'API ────────────────────────────────────────────────────────────────
sec "2. API météo (weather-api, service système)"
API_STATE="inconnu"
if [ ! -f "$API_UNIT" ]; then
  bad "Unité absente : $API_UNIT — install-kiosk.sh n'a pas été exécuté (ou pas avec sudo)"
elif grep -q '__INSTALL_DIR__\|__USER__' "$API_UNIT"; then
  bad "L'unité installée contient encore __INSTALL_DIR__ / __USER__ : substitution ratée"
else
  ok "unité installée et substituée"
fi
if have systemctl; then
  API_STATE="$(s_is weather-api)"
  show "ActiveState" sh -c "systemctl show weather-api -p ActiveState -p SubState --value 2>/dev/null | tr '\n' '/'"
  show "enabled" sh -c 'systemctl is-enabled weather-api 2>&1'
  show "NRestarts" sh -c 'systemctl show weather-api -p NRestarts --value 2>/dev/null'
  show "code exec" sh -c "systemctl show weather-api -p ExecMainCode -p ExecMainStatus -p Result --value 2>/dev/null | tr '\n' ' '"
  case "$API_STATE" in
    active) ok "weather-api : actif" ;;
    failed) bad "weather-api : failed"
            note "203/EXEC = script absent ou non exécutable · 217 = User= invalide · 200 = chemin faux · 1 = l'app rend la main" ;;
    *)      bad "weather-api : ${API_STATE:-inconnu} — rien sur le port $PORT, la page d'erreur de Chromium est donc vraie" ;;
  esac
  NRS="$(s_f weather-api NRestarts)"
  case "${NRS:-0}" in 0|null) : ;; *) warn "weather-api a redémarré $NRS fois depuis le boot : instable" ;; esac
else
  warn "systemctl absent : ce diagnostic suppose Raspberry Pi OS complet (ou systemd en panne)"
fi
[ -x "$REPO/scripts/run-api.sh" ] && ok "scripts/run-api.sh exécutable" \
  || bad "scripts/run-api.sh absent ou non exécutable → ExecStart échoue en 203/EXEC"
if [ -d "$REPO/api/.venv" ]; then
  ok "venv de l'API présent : $(out "$REPO/api/.venv/bin/python" -V)"
else
  warn "api/.venv absent : run-api.sh passe par « uv run », qui doit alors créer l'environnement — impossible sans réseau au boot"
fi

# ── 3. Port et santé ────────────────────────────────────────────────────────
sec "3. Écoute sur le port $PORT"
if [ -n "${PORT_REJETE:-}" ]; then
  bad "PORT=« ${PORT_REJETE} » dans .env n'est pas un port entre 1 et 65535 : tous les contrôles ci-dessous sont faits sur 8000"
fi
LISTEN=""
if have ss; then LISTEN="$(ss -ltn 2>/dev/null | grep ":$PORT " | head -3)"
elif have netstat; then LISTEN="$(netstat -ltn 2>/dev/null | grep "\.$PORT " | head -3)"
fi
if [ -n "$LISTEN" ]; then
  ok "le port $PORT écoute"
  printf '%s\n' "$LISTEN" | while IFS= read -r l; do note "$l"; done
else
  bad "rien n'écoute sur le port $PORT"
fi
HTTP=""
if have curl; then
  HTTP="$(curl -s -m 5 -o /dev/null -w '%{http_code}' "$HEALTH_URL" 2>/dev/null)"
  case "$HTTP" in
    200) ok "/api/health répond 200"
         note "$(curl -s -m 5 "$HEALTH_URL" 2>/dev/null | head -c 240)" ;;
    ""|000) bad "/api/health injoignable sur $HEALTH_URL" ;;
    *) bad "/api/health répond HTTP $HTTP (attendu 200)" ;;
  esac
  ROOT_HTML="$(curl -s -m 5 "${DASH_URL}" 2>/dev/null | head -c 120 | tr -d '\n')"
  case "$ROOT_HTML" in
    *'DOCTYPE'*|*'<html'*|*'<HTML'*) ok "le dashboard est servi sur /" ;;
    *) bad "/ ne renvoie pas de HTML : ${ROOT_HTML:-(vide)} — web/dist absent ? « make build » sur le poste de dev, puis livrer web/dist" ;;
  esac
else
  warn "curl absent : sonde de santé sautée"
fi
BIND_HOST_V="$(env_get BIND_HOST 127.0.0.1)"
case "$BIND_HOST_V" in
  127.0.0.1|localhost|::1) : ;;
  *) warn "BIND_HOST=$BIND_HOST_V : l'API n'écoute pas sur 127.0.0.1 alors que le kiosque y pointe" ;;
esac

# ── 4. Le kiosque ───────────────────────────────────────────────────────────
sec "4. Kiosque (weather-kiosk, service utilisateur)"
K_STATE="inconnu"
if [ ! -f "$KIOSK_UNIT" ]; then
  bad "Unité absente : $KIOSK_UNIT"
else
  grep -q '__INSTALL_DIR__' "$KIOSK_UNIT" && bad "L'unité kiosque installée contient encore __INSTALL_DIR__"
  show "ExecStart" grep -h '^ExecStart=' "$KIOSK_UNIT"
  show "WantedBy" grep -h '^WantedBy=' "$KIOSK_UNIT"
  show "PartOf" grep -h '^PartOf=' "$KIOSK_UNIT"
  show "enabled" sh -c "systemctl --user is-enabled weather-kiosk 2>&1"
  show "active" sh -c "systemctl --user is-active weather-kiosk 2>&1"
  show "état" sh -c "systemctl --user show weather-kiosk -p SubState -p Result -p ExecMainCode -p ExecMainStatus -p NRestarts --value 2>/dev/null | tr '\n' ' '"
  K_STATE="$(u_is weather-kiosk)"
  case "$K_STATE" in
    active) ok "weather-kiosk : actif" ;;
    failed) bad "weather-kiosk : failed (result=$(u_f weather-kiosk Result), exec=$(u_f weather-kiosk ExecMainCode)/$(u_f weather-kiosk ExecMainStatus))" ;;
    *)      bad "weather-kiosk : ${K_STATE:-injoignable} (sub=$(u_f weather-kiosk SubState))"
            note "Personne ne relance Chromium et surtout personne ne recharge la page : l'écran reste figé." ;;
  esac
  [ "$(u_en weather-kiosk)" = "enabled" ] || bad "kiosque non « enabled » : il ne repartira pas au boot"
fi
[ -f "$REPO/kiosk/kiosk.sh" ] && [ -x "$REPO/kiosk/kiosk.sh" ] \
  && ok "kiosk/kiosk.sh exécutable" \
  || bad "kiosk/kiosk.sh absent ou non exécutable → ExecStart échoue en 203/EXEC"

CHROME_PID="$(pgrep -f 'chromium|chrome' 2>/dev/null | head -1)"
if [ -n "${CHROME_PID:-}" ]; then
  CG=""
  [ -r "/proc/$CHROME_PID/cgroup" ] && CG="$(tr '\0' '\n' < "/proc/$CHROME_PID/cgroup" | grep -m1 'user@\|init.scope')"
  ok "Chromium vivant (pid $CHROME_PID)"
  note "cgroup : ${CG:-inconnu}   MainPID du service : $(u_f weather-kiosk MainPID)"
  [ "$K_STATE" = "active" ] || bad "Chromium tourne alors que le service est « $K_STATE » : Chromium ORPHELIN, lancé hors systemd (à la main, ou par un autostart du bureau). systemd ne le relance pas et sa page d'erreur reste affichée sans limite."
else
  if [ "$K_STATE" = "active" ]; then
    warn "service actif mais aucun Chromium : kiosk.sh cherche encore son binaire ?"
  else
    warn "aucun Chromium, service arrêté : l'écran garde sa dernière image"
  fi
fi
show "binaire" sh -c 'command -v chromium chromium-browser google-chrome 2>/dev/null | tr "\n" " "'
if [ -d "$RUN_HOME/.meteopi-kiosk" ]; then
  warn "profil kiosque existant ($(du -sh "$RUN_HOME/.meteopi-kiosk" 2>/dev/null | cut -f1)) : un profil abîmé fait planter Chromium en boucle → « rm -rf ~/.meteopi-kiosk »"
fi
if [ -f "$RUN_HOME/.local/state/meteopi/kiosk.log" ]; then
  ok "journal fichier du kiosque : $RUN_HOME/.local/state/meteopi/kiosk.log"
  tail -6 "$RUN_HOME/.local/state/meteopi/kiosk.log" | while IFS= read -r l; do note "$l"; done
else
  warn "pas de $RUN_HOME/.local/state/meteopi/kiosk.log : le kiosk.sh installé est ancien"
  note "les logs du kiosque sont dans le journal UTILISATEUR : journalctl --user -u weather-kiosk"
  note "un « journalctl -u weather-kiosk » sans --user répondra toujours « No entries »"
fi

# ── 5. Mémoire, disque, OOM ─────────────────────────────────────────────────
sec "5. Mémoire, disque, OOM"
show "mémoire" sh -c 'free -m 2>/dev/null | head -2 | tr "\n" " "'
show "disque /" sh -c 'df -h / 2>/dev/null | tail -1'
show "top RAM" sh -c "ps -eo rss,comm --sort=-rss 2>/dev/null | sed -n '2,4p' | tr '\n' '|'"
AVAIL_MB="$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo 2>/dev/null)"
# Même règle que partout : une comparaison numérique n'est tentée que sur une
# valeur sûre. Un /proc/meminfo inhabituel (ou un awk tronqué) ne doit pas
# faire mourir le diagnostic — c'est lui qu'on lance justement pour comprendre.
case "${AVAIL_MB:-}" in
  ''|*[!0-9]*) : ;;
  *) if [ "$AVAIL_MB" -lt 80 ]; then bad "il ne reste que ${AVAIL_MB} Mo disponibles : Chromium finit tué par l'OOM killer"
     elif [ "$AVAIL_MB" -lt 250 ]; then warn "${AVAIL_MB} Mo disponibles : juste pour Chromium + uvicorn"
     else ok "${AVAIL_MB} Mo disponibles"; fi ;;
esac
DISK_USE="$(df -P / 2>/dev/null | awk 'NR==2 {gsub("%","",$5); print $5}')"
case "${DISK_USE:-0}" in
  ''|*[!0-9]*) : ;;
  9[0-9]|100) bad "disque racine à ${DISK_USE}% : Chromium et uvicorn ne peuvent plus écrire, et Chromium meurt sans rien dire" ;;
  *) : ;;
esac
OOM="$( { journalctl -k -S -24h --no-pager 2>/dev/null || true; dmesg 2>/dev/null || true; } \
      | grep -iE 'out of memory|killed process|oom-kill' | tail -3)"
if [ -n "$OOM" ]; then
  bad "processus tués par l'OOM killer (24 h) :"
  printf '%s\n' "$OOM" | while IFS= read -r l; do note "$l"; done
else
  ok "aucune trace d'OOM (relance avec sudo si journalctl est muet)"
fi

# ── 6. Logs ─────────────────────────────────────────────────────────────────
sec "6. Dernières traces"
printf '       ── weather-api (journal système) ──\n'
if have journalctl; then
  journalctl -u weather-api -n 12 --no-pager -o short-iso 2>&1 | tail -12 | while IFS= read -r l; do note "$l"; done
  printf '       ── weather-kiosk (journal UTILISATEUR : --user obligatoire) ──\n'
  as_user 'journalctl --user -u weather-kiosk -n 12 --no-pager -o short-iso' 2>&1 | tail -12 | while IFS= read -r l; do note "$l"; done
else
  note "journalctl absent"
fi

# ── 7. .env (secrets masqués) ───────────────────────────────────────────────
sec "7. Configuration (.env)"
if [ -f "$ENV_FILE" ]; then
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in ''|'#'*) continue ;; esac
    key="${line%%=*}"; val="${line#*=}"
    case "$key" in *KEY*|*TOKEN*|*SECRET*|*PASS*) val="${val:0:3}…" ;; esac
    printf '       %-20s %s\n' "$key" "$val"
  done < "$ENV_FILE"
else
  warn "aucun $ENV_FILE : paramètres par défaut (Yvonand, Open-Meteo, 127.0.0.1:8000)"
fi

# ── Verdict ─────────────────────────────────────────────────────────────────
sec "Verdict"
printf '  %sOK %d%s   %s!! %d%s   %sKO %d%s\n' \
  "$C_OK" "$PASS" "$C_0" "$C_WARN" "$WARN" "$C_0" "$C_BAD" "$FAIL" "$C_0"
if [ "$FAIL" -eq 0 ]; then
  echo "  Rien de bloquant : si l'écran montre une page d'erreur, recharge le kiosque"
  echo "  (systemctl --user restart weather-kiosk) et regarde la section 6."
else
  printf '\n  Causes candidates, dans l ordre :\n'
  printf '%s' "$FINDINGS"
  cat <<'HELP'

  Comprendre :
    · Le dashboard ne meurt jamais : il garde ses dernières données (bandeau
      ambre) et réessaie toutes les 60 s. Une page d'erreur Chromium prouve
      qu'une navigation a eu lieu pendant que le port était mort.
    · Un service « inactive (dead) » avec Restart=always = quelqu'un l'a
      arrêté (cible graphique arrêtée, logout, stop manuel) : un crash, lui,
      s'affiche « failed ». Les logs du kiosk.sh récent le disent noir sur
      blanc : « arrêt demandé par systemd », pas de crash.
    · Les logs du kiosque sont dans le journal UTILISATEUR :
      journalctl --user -u weather-kiosk -f
HELP
fi
exit 0
