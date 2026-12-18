#!/usr/bin/env bash
# Construit le paquet .deb d'Ubuntu Doctor AI.
#
#   PYVER=3.12 packaging/build-deb.sh          # Ubuntu 24.04 LTS (défaut)
#   PYVER=3.10 packaging/build-deb.sh          # Ubuntu 22.04 LTS
#   SKIP_DESKTOP=1 packaging/build-deb.sh      # moteur seul (tests, CI sans WebKitGTK)
#
# Les dépendances Python sont embarquées (wheels binaires pour la version de
# Python ciblée) dans /usr/lib/ubuntu-doctor-ai/site : aucune dépendance aux
# paquets python3-* de la distribution, dont les versions varient.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${VERSION:-0.2.0}"
PYVER="${PYVER:-3.12}"
ARCH="${ARCH:-amd64}"
SKIP_DESKTOP="${SKIP_DESKTOP:-0}"
OUT="${OUT:-$ROOT/dist}"
PKG="ubuntu-doctor-ai_${VERSION}_${ARCH}"
STAGE="$(mktemp -d)/$PKG"

case "$ARCH" in
  amd64) PLAT=x86_64 ;;
  arm64) PLAT=aarch64 ;;
  *) echo "architecture non prise en charge : $ARCH" >&2; exit 1 ;;
esac

echo "==> Préparation de $PKG (Python $PYVER)"
install -d "$STAGE/DEBIAN" "$STAGE/usr/bin" "$STAGE/usr/lib/ubuntu-doctor-ai/site" \
  "$STAGE/usr/share/ubuntu-doctor-ai/diagnostic-rules" "$STAGE/usr/share/polkit-1/actions" \
  "$STAGE/usr/share/applications" "$STAGE/usr/share/doc/ubuntu-doctor-ai"

# 1) Application desktop (Tauri)
if [ "$SKIP_DESKTOP" != "1" ]; then
  echo "==> Interface + binaire Tauri"
  (cd "$ROOT/apps/desktop" && npm ci && npm run build)
  (cd "$ROOT/apps/desktop/src-tauri" && cargo build --release --features custom-protocol)
  install -m 0755 "$ROOT/apps/desktop/src-tauri/target/release/ubuntu-doctor-desktop" "$STAGE/usr/bin/ubuntu-doctor-ai"
  for s in 32x32:32x32 128x128:128x128 128x128@2x:256x256 icon:512x512; do
    src="${s%%:*}"; dst="${s##*:}"
    install -D -m 0644 "$ROOT/apps/desktop/src-tauri/icons/$src.png" "$STAGE/usr/share/icons/hicolor/$dst/apps/ubuntu-doctor-ai.png"
  done
  install -m 0644 "$ROOT/packaging/deb/ubuntu-doctor-ai.desktop" "$STAGE/usr/share/applications/"
else
  echo "==> SKIP_DESKTOP=1 : moteur seul"
fi

# 2) Moteur Python + dépendances embarquées
echo "==> Moteur et dépendances (wheels cp${PYVER/./})"
python3 -m pip install --quiet --no-compile --no-warn-conflicts --target "$STAGE/usr/lib/ubuntu-doctor-ai/site" \
  --python-version "$PYVER" --implementation cp --only-binary=:all: \
  --platform "manylinux2014_${PLAT}" --platform "manylinux_2_17_${PLAT}" --platform "manylinux_2_28_${PLAT}" \
  -r "$ROOT/backend/requirements.txt"
cp -r "$ROOT/backend/app" "$STAGE/usr/lib/ubuntu-doctor-ai/site/app"
find "$STAGE/usr/lib/ubuntu-doctor-ai/site" -name '__pycache__' -type d -prune -exec rm -rf {} +
rm -rf "$STAGE/usr/lib/ubuntu-doctor-ai/site/bin"
install -m 0755 "$ROOT/packaging/deb/ubuntu-doctor-engine" "$STAGE/usr/lib/ubuntu-doctor-ai/ubuntu-doctor-engine"

# 3) Helper privilégié + Polkit + règles
install -m 0755 "$ROOT/packaging/helper/ubuntu-doctor-helper" "$STAGE/usr/lib/ubuntu-doctor-ai/ubuntu-doctor-helper"
install -m 0644 "$ROOT/packaging/polkit/ai.ubuntudoctor.helper.policy" "$STAGE/usr/share/polkit-1/actions/"
install -m 0644 "$ROOT/shared/diagnostic-rules/ruleset.json" "$STAGE/usr/share/ubuntu-doctor-ai/diagnostic-rules/"
install -m 0644 "$ROOT/LICENSE" "$STAGE/usr/share/doc/ubuntu-doctor-ai/copyright"

# 4) Métadonnées Debian
SIZE="$(du -sk "$STAGE/usr" | cut -f1)"
sed -e "s/@VERSION@/$VERSION/" -e "s/@ARCH@/$ARCH/" -e "s/@PYMIN@/$PYVER/" -e "s/@SIZE@/$SIZE/" \
  "$ROOT/packaging/deb/control.in" > "$STAGE/DEBIAN/control"
if [ "$SKIP_DESKTOP" = "1" ]; then
  sed -i -e 's/ libwebkit2gtk-4.1-0, libgtk-3-0,//' "$STAGE/DEBIAN/control"
fi
install -m 0755 "$ROOT/packaging/deb/postinst" "$ROOT/packaging/deb/postrm" "$STAGE/DEBIAN/"
(cd "$STAGE" && find usr -type f -exec md5sum {} + > DEBIAN/md5sums)

mkdir -p "$OUT"
dpkg-deb --root-owner-group --build "$STAGE" "$OUT/$PKG.deb" >/dev/null
echo "==> $OUT/$PKG.deb"
sha256sum "$OUT/$PKG.deb" > "$OUT/$PKG.deb.sha256"
echo "    (signer l'artefact avant publication : voir docs/installation.md)"
