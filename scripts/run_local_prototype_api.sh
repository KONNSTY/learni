#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
API_DIR="$ROOT/apps/api"
ENV_FILE="$API_DIR/.env"
CACHE_HOME="${XDG_CACHE_HOME:-$HOME/.cache}"
VENV="$CACHE_HOME/learni-api-venv"
SOURCE_CACHE="$CACHE_HOME/learni-api-src"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Fehlt: $ENV_FILE (zuerst aus apps/api/.env.example erstellen und lokal befüllen)." >&2
  exit 1
fi
if ! command -v uv >/dev/null 2>&1; then
  echo "uv ist erforderlich: https://docs.astral.sh/uv/" >&2
  exit 1
fi

mkdir -p "$CACHE_HOME"
if [[ ! -x "$VENV/bin/python" ]]; then
  uv venv --python 3.12 "$VENV"
fi
if [[ -f "$API_DIR/uv.lock" ]]; then
  UV_PROJECT_ENVIRONMENT="$VENV" uv sync --project "$API_DIR" --locked --python 3.12
else
  uv pip install --python "$VENV/bin/python" -e "$API_DIR"
fi

# Documents/GitHub can be cloud-synced on macOS; a local cache keeps Python
# imports and the small content pack independent of on-demand file hydration.
mkdir -p "$SOURCE_CACHE"
rm -rf "$SOURCE_CACHE/learni_api" "$SOURCE_CACHE/content"
cp -R "$API_DIR/learni_api" "$SOURCE_CACHE/learni_api"
cp -R "$ROOT/content" "$SOURCE_CACHE/content"

LAN_IP="${LEARNI_LAN_IP:-}"
if [[ -z "$LAN_IP" ]] && command -v ipconfig >/dev/null 2>&1; then
  LAN_IP="$(ipconfig getifaddr en0 2>/dev/null || true)"
fi
CORS_ORIGINS="http://localhost:8081,http://127.0.0.1:8081,http://localhost:8097,http://127.0.0.1:8097"
if [[ -n "$LAN_IP" ]]; then
  CORS_ORIGINS="$CORS_ORIGINS,http://$LAN_IP:8081,http://$LAN_IP:8097"
fi

cd "$API_DIR"
exec env \
  PYTHONPATH="$SOURCE_CACHE${PYTHONPATH:+:$PYTHONPATH}" \
  CONTENT_DIR="$SOURCE_CACHE/content" \
  LOCAL_AUTH_DB="$ROOT/var/learni_local_users.json" \
  CORS_ORIGINS="$CORS_ORIGINS" \
  APP_ENV=dev FIREBASE_PROJECT_ID= FIREBASE_AUTH_EMULATOR_HOST= DATABASE_URL= \
  "$VENV/bin/uvicorn" learni_api.main:app \
    --env-file "$ENV_FILE" --host "${LEARNI_API_HOST:-127.0.0.1}" --port "${PORT:-8000}"
