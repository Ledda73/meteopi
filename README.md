# 🌦️ MétéoPi — dashboard météo kiosque pour Raspberry Pi

Dashboard météo plein écran pensé pour un **écran tactile 800×480 en paysage**
(Waveshare 5" HDMI et similaires), lancé en **mode kiosque Chromium** au
démarrage du Raspberry Pi.

```
┌────────────────────────────────────────────────────────┐
│ 📍 Yvonand, Suisse · Open-Meteo          14:32:07  ⟳  │
│                                    samedi 28 novembre  │
│ ┌───────────────┐  ┌────────┬────────┬────────┐        │
│ │  ⛅            │  │ VENT   │ HUMID. │ PRESSION│       │
│ │   7°          │  │ 12 km/h│  84 %  │ 1013 hPa│       │
│ │ Partiellement │  ├────────┼────────┼────────┤        │
│ │ nuageux       │  │ UV     │ PRÉCIP │ SOLEIL  │       │
│ │ ressenti 4°   │  │ 1      │ 0 mm/h │ 07:53→16:48│    │
│ └───────────────┘  └────────┴────────┴────────┘        │
│ ┌────────────────── courbe 24 h ─────────────────────┐ │
│ └────────────────────────────────────────────────────┘ │
│ [ sam ] [ dim ] [ lun ] [ mar ] [ mer ] [ jeu ]        │
└────────────────────────────────────────────────────────┘
```

## ✨ Ce qu'il fait

- **Météo courante** : température, ressenti, libellé, icône jour/nuit.
- **6 métriques** : vent + rafales + direction, humidité, pression, indice UV,
  précipitations, lever/coucher du soleil.
- **Courbe des 24 h** (température + probabilité de pluie, marqueur « maintenant »).
- **Prévision 6 jours** tactile : **touche un jour → la courbe bascule sur ce jour**.
- **Auto-rafraîchissement** toutes les 10 min, re-essai 60 s en cas de panne.
- **Cache intelligent** : si le fournisseur tombe, le dashboard affiche les
  dernières données connues (bandeau ambre) au lieu de mourir.
- Kiosque : pas de curseur, pas de veille, Chromium relancé s'il plante.

## 🧱 Architecture

| Dossier | Rôle |
|---|---|
| `api/` | Backend **Python 3.11+ / FastAPI** (géré par **uv**) : proxy météo + cache + sert le frontend buildé |
| `web/` | Frontend **Vite + TypeScript** (géré par **pnpm**), zéro dépendance runtime, icônes SVG maison |
| `kiosk/` | Scripts + unités systemd pour le Raspberry Pi |
| `scripts/` | Lancement de l'API pour systemd |

Un seul process en production : **uvicorn sur `127.0.0.1:8000`** sert à la fois
`/api/*` et le dashboard — et rien d'autre que la machine elle-même ne peut
l'atteindre (voir [Exposition réseau](#-exposition-réseau)).

### Fournisseurs météo (interchangeables)

| Fournisseur | Clé API | Notes |
|---|---|---|
| **Open-Meteo** (défaut) | aucune | gratuit, parfait en l'état |
| **Tomorrow.io** | `TOMORROW_IO_API_KEY` | activé dès que la clé est dans `.env` (ou `METEO_PROVIDER=tomorrow.io`) |

> 💡 Mapbox et LocationIQ ne sont **pas** des API météo (cartes, géocodage,
> itinéraires) — c'est pourquoi le fournisseur météo proposé ici est
> Tomorrow.io, que tu possèdes déjà.

Le backend normalise tout en **codes WMO** : les deux fournisseurs produisent
exactement le même JSON, les libellés français sont calculés côté API
(`app/wmo.py`), et les codes Tomorrow.io sont traduits via `app/tomorrow_codes.py`
(+ calcul lever/coucher du soleil maison dans `app/sun.py`, l'API Tomorrow.io
ne les fournit pas).

## 🚀 Développement (poste de dev)

```bash
cp .env.example .env          # optionnel : par défaut → Yvonand / Open-Meteo
make install                  # uv sync + pnpm install

make api                      # terminal 1 : API sur http://localhost:8000
make web                      # terminal 2 : Vite sur http://localhost:5173 (proxy /api)

make test                     # tests backend (pytest)
make build                    # compile web/dist
make run                      # mode prod local : http://localhost:8000 = dashboard complet
```

## 🍓 Déploiement Raspberry Pi (kiosque)

Prérequis : Raspberry Pi OS **avec bureau** (Bullseye/Bookworm), accès SSH, écran en paysage.

### 1. Amener le projet sur le Pi

**Option A — paquet avec frontend déjà compilé (recommandé).** Le Pi n'a alors
besoin ni de Node, ni de pnpm, ni du registre npm :

```bash
make build                             # sur le poste de dev → web/dist
cd .. && tar --exclude='node_modules' --exclude='.venv' --exclude='.pytest_cache' \
           --exclude='.uv-cache' --exclude='.env' -czf meteopi.tar.gz meteopi
scp meteopi.tar.gz pi@<ip-du-pi>:~/    # puis : tar xzf meteopi.tar.gz
```

**Option B — cloner le dépôt** (le frontend sera compilé sur le Pi) :

```bash
git clone <repo> ~/meteopi
```

### 2. Installer

```bash
cd ~/meteopi
cp .env.example .env && nano .env        # ville, fuseau, clé Tomorrow.io…
sudo -E ./kiosk/install-kiosk.sh         # ou : make kiosk
sudo reboot
```

Le script :

1. installe `chromium`, `unclutter` et les polices ;
2. installe `uv` dans `~/.local/bin`, puis `uv sync` ;
3. **ignore Node et pnpm si `web/dist` est déjà là** ; sinon il bootstrap pnpm
   dans `~/.local/bin` (corepack → installateur autonome → npm) et compile ;
4. pose **`weather-api.service`** (système, `127.0.0.1:8000`, redémarrage auto) ;
5. pose **`weather-kiosk.service`** (service *utilisateur*, Chromium `--kiosk`
   sur `http://127.0.0.1:8000/`, curseur caché, veille désactivée via `xset`) ;
6. rappelle les 2 réglages manuels : **login auto** (raspi-config) et
   **`consoleblank=0`** dans `cmdline.txt`.

> **`EACCES: permission denied, symlink … -> '/usr/bin/pnpm'` ?**
> `corepack enable` crée ses shims à côté de son propre binaire (`/usr/bin` sur
> Debian), ce qui est interdit à un utilisateur simple. Le script l'évite avec
> `--install-directory "$HOME/.local/bin"`. Sur une version non mise à jour,
> fais-le toi-même **sans sudo** :
>
> ```bash
> curl -fsSL https://get.pnpm.io/install.sh | sh
> export PATH="$HOME/.local/bin:$PATH" && pnpm --version
> sudo -E ./kiosk/install-kiosk.sh    # relance
> ```
>
> Même cause, autre symptôme : `su` reconstruit `PATH` depuis `/etc/login.defs`,
> où `~/.local/bin` n'existe pas — c'est pourquoi `uv sync` et `pnpm build`
> passent désormais par un lanceur qui répare le `PATH`.

### Logs & dépannage

```bash
make doctor                                     # le rapport complet, en lecture seule
journalctl -u weather-api -f                    # logs API     (service SYSTÈME)
journalctl --user -u weather-kiosk -f           # logs KIOSQUE (service UTILISATEUR)
systemctl --user status weather-kiosk           # état du kiosque
cat ~/.local/state/meteopi/kiosk.log            # le kiosque double aussi sa sortie ici
sudo systemctl restart weather-api
curl -s localhost:8000/api/health               # sonde de santé
DASH_URL=http://192.168.1.50:8000/ kiosk/kiosk.sh # pointer le kiosque vers un AUTRE serveur
                                                  # (sur l'autre machine : BIND_HOST à ouvrir)
```

> **`journalctl -u weather-kiosk` répond « No entries found » : ce n'est pas un
> bug.** `weather-kiosk` est un service **utilisateur** ; son journal est celui
> de l'utilisateur, et il faut `journalctl --user`. Sans le `--user`, on croit
> que le kiosque n'a rien dit alors qu'il a tout dit. Le vérifier :
> `loginctl show-user pi -p Linger` doit répondre `linger=yes`, sinon le kiosque
> n'a pas de session hors connexion et il ne démarre pas au boot.

> **L'écran est tête en bas ?** `journalctl --user -u weather-kiosk | grep écran`
> dit ce que le kiosque a demandé et ce que la dalle a accepté. Le sens voulu est
> `METEOPI_ECRAN_ROTATION` (`inverted` par défaut, voir *Écran tactile* plus
> bas) : la rotation est un réglage du dépôt précisément parce qu'un
> `raspi-config` fait à la main s'efface sans laisser de trace.

### Écran tactile

- **Rotation : réglée par le dépôt, pas par `raspi-config`.** `METEOPI_ECRAN_ROTATION`
  (défaut `inverted`) est appliquée par `kiosk.sh` via `xrandr` à chaque tour de
  boucle. Une rotation réglée à la main sur le Pi n'est dans aucun fichier suivi
  par git : elle s'efface au reflash, au changement de carte SD, parfois à un
  simple redémarrage — et l'écran se retrouve tête en bas un matin sans que rien
  n'ait changé ici. Écran monté à l'endroit : `METEOPI_ECRAN_ROTATION=none`.
- **Un seul des deux.** `display_hdmi_rotate=2` dans `/boot/firmware/config.txt`
  *et* la rotation X11 font 360° : l'écran est de nouveau faux. Le firmware sert
  quand X refuse de tourner la dalle (panneau DSI) ; le journal du kiosque le dit
  et donne la ligne à écrire.
- `./kiosk/doctor.sh` compare le sens réel des dalles (`xrandr --query`) au sens
  demandé et rend la commande qui remet tout d'aplomb.
- Le pavé tactile est nativement exploitable : les 6 jours sont des boutons,
  le bouton ⟳ force l'actualisation, curseur masqué (`unclutter`).
  Sous 180°, libinput suit la transformation RandR et le tactile garde ses
  coordonnées ; s'il partait en diagonale inverse, c'est ici qu'il faut le
  recaler (`xinput`), pas dans le dashboard.

## ⚙️ Configuration (`.env`)

| Variable | Défaut | Description |
|---|---|---|
| `METEO_PLACE` | `Yvonand, Suisse` | nom affiché |
| `METEO_LAT` / `METEO_LON` | `46.80034` / `6.74249` | coordonnées |
| `METEO_TZ` | `Europe/Zurich` | fuseau (nom IANA) |
| `METEO_PROVIDER` | `auto` | `auto`, `open-meteo` ou `tomorrow.io` |
| `TOMORROW_IO_API_KEY` | — | vide ⇒ Open-Meteo |
| `CACHE_TTL` | `600` | TTL du cache (s) |
| `PORT` | `8000` | port uvicorn |
| `BIND_HOST` | `127.0.0.1` | interface d'écoute — **localhost par défaut**, voir ci-dessous |

Les réglages du kiosque vivent dans le même `.env` (lus par
`weather-kiosk.service`) et doivent être des **entiers** : en bash, `0.5` ou
`30s` dans un calcul est une erreur *fatale*, et c'est exactement comme ça que
le kiosque est mort en silence une première fois. Une valeur invalide est
désormais rejetée, remplacée par le défaut, et écrite dans le journal.

`METEOPI_ECRAN_ROTATION` (un mot, dans une liste bornée) et `DASH_URL` (une URL)
échappent aux entiers — même règle pourtant : une valeur hors liste est
refusée, remplacée par le défaut, et écrite dans le journal.

| Variable | Défaut | Description |
|---|---|---|
| `METEOPI_PAUSE_MIN` | `3` | attente avant relance de Chromium (s) ; double à chaque crash |
| `METEOPI_PAUSE_MAX` | `30` | plafond de cette attente (s) |
| `METEOPI_CRASH_AFTER` | `20` | Chromium mort avant ça (s) compte comme un crash |
| `METEOPI_CRASH_STREAK` | `3` | crashes d'affilée ⇒ profil réinitialisé + GPU désactivé |
| `METEOPI_LOG_MAX_BYTES` | `1048576` | rotation de `kiosk.log` |
| `METEOPI_ECRAN_ROTATION` | `inverted` | sens de l'écran : `normal`/`none`, `left`, `inverted`, `right` |
| `DASH_URL` | `http://127.0.0.1:8000/` | cible du kiosque, `http(s)://` obligatoire |

### 🔒 Exposition réseau

Par défaut le serveur n'écoute que sur **`127.0.0.1`** : le dashboard n'est
joignable **que depuis la machine qui le fait tourner**, rien d'autre sur le LAN
ne peut voir le port 8000. Le kiosque vise `http://127.0.0.1:8000/`, il n'a donc
besoin d'aucun réglage supplémentaire.

Pour exposer le dashboard à d'autres machines (téléphone, autre écran) :

```bash
echo 'BIND_HOST=0.0.0.0' >> .env && sudo systemctl restart weather-api
```

Préfère une interface précise (`BIND_HOST=192.168.1.50`) à `0.0.0.0` si tu peux :
l'API n'a **aucune authentification**, tout hôte du réseau pourrait la consommer.

Trouver des coordonnées : <https://geocoding-api.open-meteo.com/v1/search?name=Ta+Ville&language=fr>

## 🔌 API

- `GET /api/weather` → payload complet (courant, 6 jours, horaires sur 6 jours)
  - `?refresh=true` force un appel fournisseur
- `GET /api/health` → `{status, provider, place, tz, cache_age_seconds}`

## 🧪 Validation visuelle (sans Raspberry Pi)

Le dépôt contient des scripts pour valider le rendu 800×480 avec un Chromium
headless (utiles en CI ou sur un poste de dev Linux sans écran) :

```bash
# 1. Une fois : libs système de Chromium sans root (.deb extraits en local)
./scripts/fetch-chrome-libs.sh

# 2. Serveur lancé (make run) puis :
PLAYWRIGHT_BROWSERS_PATH=... LD_LIBRARY_PATH=... \
uv run --no-project --with playwright python scripts/layout-audit.py   # 11 contrôles
uv run --no-project --with playwright python scripts/screenshot.py     # docs/screenshot-800x480.png
```

`layout-audit.py` vérifie : zéro scroll à 800×480, toutes les sections dans
l'écran, courbe tracée, 6 boutons de jours ≥ 40 px (tactile), changement de
jour au toucher, horloge qui tourne, bandeau d'erreur discret.
