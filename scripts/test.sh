#!/usr/bin/env bash
# Tous les tests automatisés (backend + frontend).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
echo "==> Backend (pytest)"
(cd "$ROOT/backend" && python3 -m pytest -q)
echo "==> Frontend (typecheck + vitest)"
(cd "$ROOT/apps/desktop" && npx tsc --noEmit && npx vitest run)
echo "==> Helper (syntaxe)"
sh -n "$ROOT/packaging/helper/ubuntu-doctor-helper"
echo "OK"
