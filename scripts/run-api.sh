#!/usr/bin/env bash
# Démarre l'API MétéoPi avec uv (utilisé par le service systemd).
#
# BIND_HOST : interface d'écoute. Par défaut 127.0.0.1, donc le dashboard
# n'est joignable QUE depuis le Pi lui-même (le kiosque vise 127.0.0.1).
# Pour l'exposer au réseau : BIND_HOST=0.0.0.0 (ou l'IP fixe du Pi) dans .env.
set -eu

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="$HOME/.local/bin:/usr/local/bin:$PATH"

cd "$ROOT/api"
exec uv run uvicorn app.main:app \
  --host "${BIND_HOST:-127.0.0.1}" --port "${PORT:-8000}"
