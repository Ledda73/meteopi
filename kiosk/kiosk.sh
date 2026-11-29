#!/usr/bin/env bash
# Lance Chromium en mode kiosque plein écran pour MétéoPi.
# Conçu pour Raspberry Pi OS / Debian sur écran tactile 800×480.
#
# Ce script doit survivre à tout, et surtout le RACONTER :
#   • il ne meurt pas : Chromium est relancé, avec backoff si ça tourne en rond ;
#   • il ne reste pas sur une page morte : sans API, direction offline.html,
#     qui recharge le dashboard toute seule dès que l'API revient ;
#   • il écrit dans le journal ET dans ~/.local/state/meteopi/kiosk.log
#     pourquoi Chromium s'est arrêté (code, signal, durée de la session).
#
set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# HOME est la variable dont tout le reste dépend : profil Chromium, Xauthority,
# journaux. Vide ou relative, elle ferait pointer le « rm -rf » de récupération
# sur /.meteopi-kiosk. On la résout une fois, en absolu, et on ne la relit plus.
HOME_DIR="${HOME:-}"
case "$HOME_DIR" in
  /*) : ;;
  *)  HOME_DIR="$(getent passwd "$(id -u)" 2>/dev/null | cut -d: -f6)" ;;
esac
case "$HOME_DIR" in
  /*) : ;;
  *)  HOME_DIR="/home/$(id -un 2>/dev/null || printf 'nobody')" ;;
esac
export HOME="$HOME_DIR"

export DISPLAY="${DISPLAY:-:0}"
export XAUTHORITY="${XAUTHORITY:-$HOME_DIR/.Xauthority}"

# Le pont d'accessibilité du bureau (AT-SPI) fait passer Chromium en
# « --force-renderer-accessibility » : l'arbre d'accessibilité complet est
# construit en permanence, ce qui coûte cher en mémoire pour un écran qui ne
# se pilote qu'au doigt. On le coupe net.
export NO_AT_BRIDGE=1
unset GTK_MODULES QT_ACCESSIBILITY QT_LINUX_ACCESSIBILITY_ALWAYS_ON 2>/dev/null || true

DASH_URL="${DASH_URL:-http://127.0.0.1:8000/}"
# Un DASH_URL mal orthographié dans .env (virgule, guillemet, espace) ne casse
# rien : il envoie juste le kiosque sur offline.html pour l'éternité. On préfère
# le dire et replier sur le défaut, plutôt que laisser l'écran muet.
DASH_URL_REJETE=""
case "$DASH_URL" in
  http://?*|https://?*) : ;;
  *) DASH_URL_REJETE="$DASH_URL"; DASH_URL="http://127.0.0.1:8000/" ;;
esac
API_BASE="$(printf '%s' "$DASH_URL" | sed -E 's#^(https?://[^/]+).*#\1#')"
HEALTH_URL="$API_BASE/api/health"
OFFLINE_PAGE="$SCRIPT_DIR/offline.html"
PROFILE_DIR="$HOME_DIR/.meteopi-kiosk"

LOG_DIR="${METEOPI_LOG_DIR:-$HOME_DIR/.local/state/meteopi}"
LOG_FILE="$LOG_DIR/kiosk.log"

# ── les repères numériques, sécurisés avant d'entrer dans un calcul ──────────
# Une erreur arithmétique est FATALE dans un script non interactif : le kiosque
# s'arrête là, code 1, sans une ligne de journal — exactement la panne « l'écran
# est figé et journalctl ne dit rien » qu'on est en train d'enterrer. Toute
# valeur venant de l'environnement est donc validée (chiffres seuls) ET bornée.
#
# La comparaison numérique n'est tentée que sur 10 chiffres ou moins : au-delà,
# bash déborde et « [ » répondrait « integer expression expected ».
#
# Résultat dans la variable globale ENTIER, jamais par « $(entier …) » : une
# substitution crée un sous-shell, et les rejets qu'on veut signaler au journal
# s'y perdraient — le kiosque aurait alors corrigé la valeur en silence, ce
# qu'on ne veut surtout pas reconstituer à la main six mois plus tard.
REJETES=""
ENTIER=""
entier() { # entier <nom> <valeur> <defaut> <min> <max>
  local nom="$1" brut="${2-}" def="$3" min="$4" max="$5" v
  case "$brut" in
    # Une variable absente ou vide n'est pas une valeur abusive : c'est le
    # silence, et le défaut s'applique sans rien réclamer. Sans cette branche,
    # un .env partiel faisait sortir cinq « corrections » imaginaires du journal
    # à chaque démarrage — et le vrai rejet s'y noyait.
    '')
      v="$def" ;;
    *[!0-9]*)
      v="$def"
      REJETES="${REJETES}${REJETES:+ · }${nom} « ${brut} » n'est pas un entier → ${def}" ;;
    *)
      if [ "${#brut}" -gt 10 ] || [ "$brut" -gt "$max" ]; then
        v="$max"; REJETES="${REJETES}${REJETES:+ · }${nom}=${brut} hors limites → ${max}"
      elif [ "$brut" -lt "$min" ]; then
        v="$min"; REJETES="${REJETES}${REJETES:+ · }${nom}=${brut} hors limites → ${min}"
      else
        v="$brut"
      fi ;;
  esac
  ENTIER="$v"
}

# Repères de la boucle de surveillance — secondes entières.
entier METEOPI_PAUSE_MIN      "${METEOPI_PAUSE_MIN:-}"      3        0 3600;      PAUSE_MIN="$ENTIER"
entier METEOPI_PAUSE_MAX      "${METEOPI_PAUSE_MAX:-}"      30       1 3600;      PAUSE_MAX="$ENTIER"
entier METEOPI_CRASH_AFTER    "${METEOPI_CRASH_AFTER:-}"    20       1 3600;      CRASH_AFTER="$ENTIER"
entier METEOPI_CRASH_STREAK   "${METEOPI_CRASH_STREAK:-}"   3        1 99;        CRASH_STREAK="$ENTIER"
entier METEOPI_LOG_MAX_BYTES  "${METEOPI_LOG_MAX_BYTES:-}"  1048576  1 1073741824; LOG_MAX_BYTES="$ENTIER"

# Le backoff double entre PAUSE_MIN et PAUSE_MAX : les deux à l'envers
# produiraient une pause qui ne redescend jamais.
if [ "$PAUSE_MIN" -gt "$PAUSE_MAX" ]; then
  REJETES="${REJETES}${REJETES:+ · }METEOPI_PAUSE_MIN (${PAUSE_MIN} s) au-dessus de METEOPI_PAUSE_MAX : PAUSE_MAX relevé à ${PAUSE_MIN} s"
  PAUSE_MAX="$PAUSE_MIN"
fi

# ── rotation de l'écran ─────────────────────────────────────────────────────
# L'écran de ce kiosque se pose à l'envers : sans rotation logicielle, tout
# s'affiche la tête en bas. Ce réglage vivait dans raspi-config / config.txt,
# hors du dépôt — donc invisible, et il s'est évaporé un jour sans que le
# moindre journal dise quoi que ce soit. Il vit ici désormais : redit à chaque
# démarrage, corrigeable depuis le .env, sans retoucher au système.
#
# Valeurs = celles de xrandr. « none » se lit « normal », pour qu'un écran monté
# à l'endroit s'écrive aussi simplement qu'un écran monté à l'envers.
ROTATION_DEFAUT="inverted"
case "${METEOPI_ECRAN_ROTATION:-}" in
  '')              ROTATION_ECRAN="$ROTATION_DEFAUT" ;;
  none|normal)     ROTATION_ECRAN="normal" ;;
  left|inverted|right) ROTATION_ECRAN="$METEOPI_ECRAN_ROTATION" ;;
  *)               ROTATION_ECRAN="$ROTATION_DEFAUT"
                   REJETES="${REJETES}${REJETES:+ · }METEOPI_ECRAN_ROTATION « ${METEOPI_ECRAN_ROTATION} » n'est pas normal|left|inverted|right → ${ROTATION_DEFAUT}" ;;
esac

have() { command -v "$1" >/dev/null 2>&1; }

# La sortie d'une commande est une entrée comme une autre : « date +%s » qui
# échoue laisserait un vide dans $(( … )) et tuerait le script.
secondes() {
  local s
  s="$(date +%s 2>/dev/null)"
  case "$s" in ''|*[!0-9]*) printf '0' ;; *) printf '%s' "$s" ;; esac
}

log() {
  local line
  line="$(date '+%Y-%m-%d %H:%M:%S') [kiosque] $*"
  printf '%s\n' "$line" >&2                       # → journal systemd
  have logger && logger -t meteopi-kiosk -- "$*" 2>/dev/null || true
  mkdir -p "$LOG_DIR" 2>/dev/null || true
  if [ -f "$LOG_FILE" ]; then
    local size
    # des chiffres seuls, sans les blancs que certaines versions de wc ajoutent
    size="$(wc -c < "$LOG_FILE" 2>/dev/null | tr -dc '0-9')"
    if [ -z "$size" ] || [ "${#size}" -gt 10 ] || [ "$size" -gt "$LOG_MAX_BYTES" ]; then
      mv -f "$LOG_FILE" "$LOG_FILE.1" 2>/dev/null || true
    fi
  fi
  printf '%s\n' "$line" >> "$LOG_FILE" 2>/dev/null || true
}

# Les valeurs rejetées sont dites une fois, ici, dès que le journal existe :
# un repli silencieux sur la valeur par défaut est une panne qu'on ne voit plus.
if [ -n "$DASH_URL_REJETE" ]; then
  log "DASH_URL « ${DASH_URL_REJETE} » n'est pas une URL http(s) → ${DASH_URL}"
fi
[ -n "$REJETES" ] && log "paramètres corrigés : ${REJETES}"

# ── dormir sans être sourd au signal d'arrêt ─────────────────────────────────
# « sleep 30 » en avant-plan rend bash sourd au SIGTERM jusqu'à la fin du sleep.
# systemd (TimeoutStopSec=20) finit donc par tuer à l'électricité : aucune ligne
# « arrêt demandé » dans le journal, et l'unité passe en inactive (dead) sans
# explication — la panne qu'on cherche à faire parler. Le sleep passe en
# arrière-plan, et « wait » cède la place au trap dès le premier signal.
DORT=""
reveil() { [ -n "$DORT" ] && kill "$DORT" 2>/dev/null; DORT=""; return 0; }

dormir() { # dormir <secondes entières>
  local duree="${1-0}"
  case "$duree" in ''|*[!0-9]*) duree="$PAUSE_MIN" ;; esac
  [ "$duree" -gt 0 ] || return 0
  sleep "$duree" & DORT=$!
  wait "$DORT" 2>/dev/null      # interrompu par TERM/INT : le trap s'exécute de suite
  DORT=""
  return 0
}

# ── le service peut démarrer avant la session graphique : on attend l'écran ─
wait_for_x() {
  have xdpyinfo || return 0
  local waited=0
  while ! xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; do
    [ $((waited % 30)) -eq 0 ] && log "en attente du serveur X $DISPLAY (${waited} s) — pas encore de session graphique"
    dormir 5
    waited=$((waited + 5))
  done
  [ "$waited" -gt 0 ] && log "serveur X prêt après ${waited} s"
  return 0
}

api_up() { have curl || return 0; curl -fsS -m 3 -o /dev/null "$HEALTH_URL" 2>/dev/null; }

# ── tourner l'écran dans le sens où la dalle est montée ──────────────────────
# xrandr énumère les rotations supportées en plaçant en premier, entre
# parenthèses, celle qui s'applique : « HDMI-1 connected 800x480+0+0
# (inverted right normal left x axis y axis) ». On s'en sert pour ne
# reprogrammer l'écran que s'il n'y est pas déjà : le refaire à chaque relance
# de Chromium ferait clignoter la dalle pendant toute une boucle de crash.
sorties_ecran() {
  xrandr --query 2>/dev/null | awk '/ connected/ {print $1}'
}

rotation_courante() { # rotation_courante <sortie> → « normal », « inverted »… (vide si illisible)
  xrandr --query 2>/dev/null \
    | awk -v s="$1" '$1 == s && / connected/ {print; exit}' \
    | sed -n 's/.*(\([a-z]*\).*/\1/p'
}

# Un refus du panneau ne sert à rien répété toutes les 3 s : on le dit une fois.
ROTATION_DEJADITE=""
rotation_ecran() {
  if ! have xrandr; then
    if [ -z "$ROTATION_DEJADITE" ]; then
      ROTATION_DEJADITE=1
      log "xrandr introuvable : rotation « ${ROTATION_ECRAN} » non appliquée (sudo apt install x11-xserver-utils)"
    fi
    return 0
  fi

  local sorties sortie courante
  sorties="$(sorties_ecran)"
  if [ -z "$sorties" ]; then
    if [ -z "$ROTATION_DEJADITE" ]; then
      ROTATION_DEJADITE=1
      log "aucune sortie d'écran connectée sur X $DISPLAY : rotation « ${ROTATION_ECRAN} » non appliquée"
    fi
    return 0
  fi

  # Les noms de sorties X ne contiennent jamais d'espace : la découpe est sûre.
  for sortie in $sorties; do
    courante="$(rotation_courante "$sortie")"
    if [ "$courante" = "$ROTATION_ECRAN" ]; then
      continue
    fi
    if xrandr --output "$sortie" --rotate "$ROTATION_ECRAN" 2>/dev/null; then
      log "écran ${sortie} tourné en « ${ROTATION_ECRAN} »${courante:+ (il était « ${courante} »)}"
    elif [ -z "$ROTATION_DEJADITE" ]; then
      ROTATION_DEJADITE=1
      log "le panneau ${sortie} refuse la rotation « ${ROTATION_ECRAN} » côté X : tourner la dalle au firmware — display_hdmi_rotate=2 dans /boot/firmware/config.txt (0 normal, 1 à 90°, 2 à 180°, 3 à 270°), puis redémarrer"
    fi
  done
  return 0
}

# Cible de la navigation : le dashboard s'il répond, sinon la page de repli
# (elle se recharge jusqu'au retour de l'API — c'est ce qui empêche l'écran
# de rester figé sur « 127.0.0.1 a refusé de se connecter »).
kiosk_target() {
  if api_up; then printf '%s' "$DASH_URL"; return 0; fi
  local u="${DASH_URL//%/%25}"
  u="${u//:/%3A}"; u="${u//\//%2F}"
  printf 'file://%s?u=%s' "$OFFLINE_PAGE" "$u"
}

signal_name() { have kill && kill -l "${1:-0}" 2>/dev/null | head -1 || printf 'signal %s' "${1:-?}"; }

# ── écran toujours allumé, curseur invisible ────────────────────────────────
xset s off     2>/dev/null || true
xset -dpms     2>/dev/null || true
xset s noblank 2>/dev/null || true
if have unclutter; then
  pgrep -x unclutter >/dev/null 2>&1 || unclutter -idle 0.1 -root &
fi

# ── binaire Chromium ────────────────────────────────────────────────────────
CHROME=""
for c in chromium chromium-browser google-chrome; do
  if have "$c"; then CHROME="$c"; break; fi
done
if [ -z "$CHROME" ]; then
  log "ERREUR : Chromium introuvable (sudo apt install chromium). Le kiosque ne peut pas démarrer."
  exit 1
fi

# Un TERM/INT reçu ici vient de systemd (ou d'un « systemctl --user stop ») :
# c'est exactement l'info qui manque quand l'unité passe en « inactive (dead) ».
trap 'log "arrêt demandé par systemd (SIGTERM) — unité stoppée, pas crashée"; exit 0' TERM
trap 'log "arrêt demandé (SIGINT)"; exit 0' INT
trap reveil EXIT          # ne pas laisser un sleep orphelin survivre au kiosque

CHROME_FLAGS=(
  --kiosk
  --user-data-dir="$PROFILE_DIR"
  --noerrdialogs
  --disable-infobars
  --disable-session-crashed-bubble
  --disable-pinch
  --overscroll-history-navigation=0
  --disable-features=TranslateUI,Translate,BackForwardCache
  --touch-events=enabled
  --start-maximized
  --check-for-update-interval=31536000
  --disable-component-update
  --no-first-run
  --no-default-browser-check
  --disable-breakpad
  --password-store=basic
  --disable-dev-shm-usage
)
EXTRA_FLAGS=""

log "démarrage du kiosque — Chromium : $CHROME · cible : $DASH_URL · profil : $PROFILE_DIR · écran : $ROTATION_ECRAN"

# ── boucle de surveillance ──────────────────────────────────────────────────
pause="$PAUSE_MIN"
crashes=0
while true; do
  wait_for_x
  rotation_ecran
  target="$(kiosk_target)"
  [ "$target" = "$DASH_URL" ] || log "API injoignable sur $HEALTH_URL → page de repli offline.html"

  started_at="$(secondes)"
  log "Chromium démarre sur $target${EXTRA_FLAGS:+ (options : $EXTRA_FLAGS)}"
  "$CHROME" "${CHROME_FLAGS[@]}" ${EXTRA_FLAGS:+"$EXTRA_FLAGS"} "$target"
  code=$?
  ran=$(( $(secondes) - started_at ))
  # L'horloge peut reculer (timesyncd au démarrage) : une durée négative
  # fausserait le diagnostic, jamais un calcul.
  [ "$ran" -lt 0 ] && ran=0

  if [ "$code" -eq 0 ]; then
    log "Chromium s'est arrêté proprement après ${ran} s (code 0)"
  elif [ "$code" -gt 128 ]; then
    sig=$((code - 128))
    log "Chromium tué par le signal ${sig} ($(signal_name "$sig")) après ${ran} s"
    [ "$sig" -eq 9 ] && log "  signal 9 = tuerie externe : soupçon d'OOM. À vérifier : free -h, et dmesg | grep -i -E 'oom|killed process'"
  else
    log "Chromium sorti avec le code $code après ${ran} s"
  fi

  if [ "$ran" -lt "$CRASH_AFTER" ]; then
    # Toute sortie courte est comptée comme une chute, code 0 compris : c'est le
    # seul garde-fou contre une relance à plein régime. « pause » ne vient que de
    # PAUSE_MIN / PAUSE_MAX, tous deux validés plus haut — le doublement ne peut
    # donc plus jamais rencontrer une valeur non entière.
    crashes=$((crashes + 1))
    pause=$((pause * 2)); [ "$pause" -gt "$PAUSE_MAX" ] && pause="$PAUSE_MAX"
  else
    crashes=0
    pause="$PAUSE_MIN"
    EXTRA_FLAGS=""
  fi

  # Trois morts coup sur coup : le profil ou le GPU sont en cause, on assainit.
  if [ "$crashes" -ge "$CRASH_STREAK" ]; then
    log "${crashes} sorties en moins de ${CRASH_AFTER} s : profil réinitialisé et GPU désactivé"
    # Le « rm -rf » de récupération ne s'autorise que sur le chemin qu'on a
    # construit nous-mêmes, jamais sur une valeur d'environnement recomposée.
    case "$PROFILE_DIR" in
      "$HOME_DIR"/*.meteopi-kiosk)
        if [ -d "$PROFILE_DIR" ]; then
          rm -rf -- "$PROFILE_DIR" && log "  profil supprimé : $PROFILE_DIR"
        fi ;;
      *) log "  profil non supprimé : $PROFILE_DIR n'est pas le profil du kiosque" ;;
    esac
    EXTRA_FLAGS="--disable-gpu"
    crashes=0
    pause="$PAUSE_MAX"
  fi

  log "nouvelle tentative dans ${pause} s"
  dormir "$pause"
done
