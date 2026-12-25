#!/usr/bin/env bash
# Linux-Pakete für OpenMill (M9.2): AppImage und .deb für Linux Mint 22.3.
#
# Voraussetzung: PyInstaller-Ordner dist/OpenMill (wie im CI gebaut).
# Aufruf aus dem Projektordner:  packaging/linux/build_linux.sh 0.9.11
# Ergebnis: dist/OpenMill-x86_64.AppImage und dist/openmill_<version>_amd64.deb
#
# appimagetool wird bei Bedarf von GitHub geladen (einmalig, ~10 MB). Für einen
# Bau ganz ohne Internet die Datei vorher nach packaging/linux/appimagetool legen.
set -euo pipefail

VERSION="${1:-0.9.11}"
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
DIST="$ROOT/dist"
APP="$DIST/OpenMill"
ICON="$ROOT/src/openmill/data/icons/openmill.png"
[ -x "$APP/OpenMill" ] || { echo "Fehlt: $APP/OpenMill (erst PyInstaller laufen lassen)"; exit 1; }

# --- AppImage -----------------------------------------------------------------
APPDIR="$DIST/OpenMill.AppDir"
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/lib/openmill" "$APPDIR/usr/share/applications" \
         "$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp -a "$APP/." "$APPDIR/usr/lib/openmill/"
cp "$HERE/openmill.desktop" "$APPDIR/openmill.desktop"
cp "$HERE/openmill.desktop" "$APPDIR/usr/share/applications/openmill.desktop"
cp "$ICON" "$APPDIR/openmill.png"
cp "$ICON" "$APPDIR/usr/share/icons/hicolor/256x256/apps/openmill.png"
cat > "$APPDIR/AppRun" <<'RUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/lib/openmill/OpenMill" "$@"
RUN
chmod +x "$APPDIR/AppRun"

TOOL="$HERE/appimagetool"
if [ ! -x "$TOOL" ]; then
  TOOL="$DIST/appimagetool"
  if [ ! -x "$TOOL" ]; then
    curl -fsSL -o "$TOOL" \
      https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
    chmod +x "$TOOL"
  fi
fi
rm -f "$DIST/OpenMill-x86_64.AppImage"
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" --no-appstream "$APPDIR" \
  "$DIST/OpenMill-x86_64.AppImage"

# --- .deb -------------------------------------------------------------------------
PKG="$DIST/deb"
rm -rf "$PKG"
mkdir -p "$PKG/DEBIAN" "$PKG/opt/openmill" "$PKG/usr/bin" "$PKG/usr/share/applications" \
         "$PKG/usr/share/icons/hicolor/256x256/apps" "$PKG/usr/share/mime/packages"
cp -a "$APP/." "$PKG/opt/openmill/"
ln -s /opt/openmill/OpenMill "$PKG/usr/bin/openmill"
cp "$HERE/openmill.desktop" "$PKG/usr/share/applications/openmill.desktop"
cp "$ICON" "$PKG/usr/share/icons/hicolor/256x256/apps/openmill.png"
cp "$HERE/openmill-mime.xml" "$PKG/usr/share/mime/packages/openmill.xml"
SIZE="$(du -sk "$PKG" | cut -f1)"
cat > "$PKG/DEBIAN/control" <<CONTROL
Package: openmill
Version: $VERSION
Section: graphics
Priority: optional
Architecture: amd64
Installed-Size: $SIZE
Depends: libc6 (>= 2.39), libegl1, libgl1, libfontconfig1, libfreetype6, libdbus-1-3, libxkbcommon0, libxkbcommon-x11-0, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-randr0, libxcb-render-util0, libxcb-shape0, libxcb-xinerama0, libxcb-xkb1
Maintainer: Lehrwerkstatt <noreply@localhost>
Description: CAD/CAM für die Lehrwerkstatt
 Zeichnen, Bild vektorisieren, Fräsbahnen, Simulation und G-Code in einem
 Programm. Läuft offline.
CONTROL
cat > "$PKG/DEBIAN/postinst" <<'POST'
#!/bin/sh
set -e
command -v update-mime-database >/dev/null && update-mime-database /usr/share/mime || true
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q /usr/share/icons/hicolor || true
exit 0
POST
cp "$PKG/DEBIAN/postinst" "$PKG/DEBIAN/postrm"
chmod 755 "$PKG/DEBIAN/postinst" "$PKG/DEBIAN/postrm"
dpkg-deb --root-owner-group --build "$PKG" "$DIST/openmill_${VERSION}_amd64.deb"
echo "Fertig: $DIST/OpenMill-x86_64.AppImage und $DIST/openmill_${VERSION}_amd64.deb"
