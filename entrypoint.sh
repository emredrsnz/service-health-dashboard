#!/bin/sh
set -e

mkdir -p "${OUTPUT_DIR:-/app/public}"

echo "[entrypoint] Erster Render (alle Quellen aus config.json)..."
python3 /app/fetch_and_render.py --once

echo "[entrypoint] Starte Hintergrund-Loop (Intervall: ${REFRESH_SECONDS:-600}s)..."
python3 /app/fetch_and_render.py &

echo "[entrypoint] Starte Webserver auf Port ${PORT:-8080}..."
cd "${OUTPUT_DIR:-/app/public}"
exec python3 -m http.server "${PORT:-8080}"
