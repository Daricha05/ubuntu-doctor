#!/usr/bin/env bash
# Prépare un poste Ubuntu 22.04/24.04 pour le développement.
set -euo pipefail
sudo apt-get update
sudo apt-get install -y --no-install-recommends \
  python3 python3-venv python3-pip \
  libwebkit2gtk-4.1-dev libgtk-3-dev libayatana-appindicator3-dev librsvg2-dev libssl-dev \
  build-essential pkg-config curl file \
  smartmontools lm-sensors pciutils usbutils nvme-cli iproute2 iputils-ping ufw
command -v cargo >/dev/null || curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y
command -v node >/dev/null || echo "Installez Node.js 20+ (https://nodejs.org) puis relancez."
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python3 -m venv "$ROOT/backend/.venv"
"$ROOT/backend/.venv/bin/pip" install -r "$ROOT/backend/requirements-dev.txt"
(cd "$ROOT/apps/desktop" && npm ci)
echo "OK. Activez le venv : source backend/.venv/bin/activate"
