#!/usr/bin/env bash
# Lance l'application desktop en développement (Tauri lance lui-même le moteur).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/apps/desktop"
[ -d node_modules ] || npm ci
exec npx tauri dev
