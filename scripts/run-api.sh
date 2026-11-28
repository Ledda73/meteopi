#!/usr/bin/env bash
# Démarre l'API MétéoPi avec uv (utilisé par le service systemd).
set -eu

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="$HOME/.local/bin:/usr/local/bin:$PATH"

cd "$ROOT/api"
exec uv run uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
