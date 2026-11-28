#!/usr/bin/env bash
# Récupère les dépendances système de Chromium headless sans root :
# télécharge les .deb Debian et les extrait dans un préfixe local.
set -euo pipefail

CACHE="${CHROME_LIBS_DIR:-/workspaces/Dev/.cache/chrome-libs}"
BASE="http://deb.debian.org/debian"
DIST="trixie"
ARCH="arm64"

PKGS=(
  libnspr4 libnss3 libx11-6 libxcb1 libxext6 libxfixes3 libxrandr2
  libxcomposite1 libxdamage1 libxkbcommon0 libgbm1 libdbus-1-3
  libatk1.0-0t64 libatspi2.0-0t64 libasound2t64 libpango-1.0-0
  libcairo2 libexpat1 libglib2.0-0t64 libdrm2 libpixman-1-0 libfreetype6
  libfontconfig1 libharfbuzz0b libgraphite2-3 libpng16-16t64 libbrotli1
  libxrender1 libxshmfence1 libthai0 libdatrie1 libfribidi0 libzhuyin1
  libxi6 libxtst6 libxss1 libcairo-gobject2 libatk-bridge2.0-0t64
)

mkdir -p "$CACHE/deb" "$CACHE/root"
cd "$CACHE/deb"

for pkg in "${PKGS[@]}"; do
  # Nom du .deb courant pour ce paquet (première occurrence dans l'index).
  file=$(awk -v p="$pkg" '
    $0 == "Package: " p { found=1 }
    found && $1 == "Filename:" { print $2; exit }
  ' /workspaces/Dev/.cache/deb/Packages 2>/dev/null || true)
  [ -z "$file" ] && file=$(awk -v p="$pkg" '
    $0 == "Package: " p { found=1 }
    found && $1 == "Filename:" { print $2; exit }
  ' "$CACHE/Packages" 2>/dev/null || true)
  if [ -z "$file" ]; then
    echo "  ! index introuvable pour $pkg — skip"
    continue
  fi
  out="${file##*/}"
  [ -f "$out" ] || curl -sfLO "$BASE/$file" || { echo "  ! download $pkg"; continue; }
  dpkg-deb -x "$out" "$CACHE/root"
done

echo "Extrait dans $CACHE/root"
find "$CACHE/root" -name 'libnspr4.so*' | head -2
