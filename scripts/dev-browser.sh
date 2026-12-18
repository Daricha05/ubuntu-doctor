#!/usr/bin/env bash
# Développement sans Tauri : moteur sur le port 8765 + interface Vite dans le navigateur.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOKEN="${UDA_SESSION_TOKEN:-dev-$(head -c 12 /dev/urandom | od -An -tx1 | tr -d ' \n')}"
(cd "$ROOT/backend" && UDA_SESSION_TOKEN="$TOKEN" UDA_DEV=1 python3 -m app --port 8765) &
ENGINE=$!
trap 'kill $ENGINE 2>/dev/null' EXIT
cd "$ROOT/apps/desktop"
[ -d node_modules ] || npm ci
echo "Interface : http://127.0.0.1:1420  ·  API docs : http://127.0.0.1:8765/docs"
VITE_UDA_PORT=8765 VITE_UDA_TOKEN="$TOKEN" npx vite --port 1420
