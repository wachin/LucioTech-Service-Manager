#!/usr/bin/env bash
# Construye un AppImage (§24).
#
# Uso, desde la raíz del proyecto y en Linux:
#
#     APPIMAGETOOL=/ruta/appimagetool ./packaging/build-appimage.sh
#
# Requisitos de compilación:
#   - python3-venv
#   - appimagetool (https://github.com/AppImage/appimagetool/releases)
#     o `sudo apt install appimagetool` si la distribución lo empaqueta.
#
# NOTA: no se ha podido ejecutar en el equipo de desarrollo (Windows).
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"

version="$(tr -d '[:space:]' < VERSION)"
[[ -n "$version" ]] || { echo "No se pudo leer la versión de VERSION" >&2; exit 1; }
app_id=luciotech-service-manager
appdir="build/${app_id}.AppDir"

appimagetool="${APPIMAGETOOL:-appimagetool}"
command -v "$appimagetool" >/dev/null 2>&1 || {
    echo "Falta appimagetool. Descárgalo y pásalo en APPIMAGETOOL=/ruta/appimagetool" >&2
    exit 1
}

rm -rf "$appdir"
mkdir -p "$appdir/usr/bin" "$appdir/usr/lib/$app_id" \
    "$appdir/usr/share/applications" "$appdir/usr/share/icons/hicolor"

python3 -m venv "$appdir/usr/lib/$app_id/venv"
"$appdir/usr/lib/$app_id/venv/bin/python" -m pip install --upgrade pip >/dev/null
"$appdir/usr/lib/$app_id/venv/bin/python" -m pip install -r requirements.txt
"$appdir/usr/lib/$app_id/venv/bin/python" -m pip install --no-deps .

cp -r packaging/icons/hicolor/. "$appdir/usr/share/icons/hicolor/"
cp packaging/luciotech-service-manager.desktop "$appdir/"
cp packaging/luciotech-service-manager.desktop "$appdir/usr/share/applications/"
cp packaging/icons/hicolor/256x256/apps/$app_id.png "$appdir/$app_id.png"
cp packaging/icons/hicolor/256x256/apps/$app_id.png "$appdir/.DirIcon"

cat > "$appdir/AppRun" <<EOF
#!/bin/sh
here="\$(dirname "\$(readlink -f "\$0")")"
exec "\$here/usr/lib/$app_id/venv/bin/$app_id" "\$@"
EOF
chmod 755 "$appdir/AppRun"

mkdir -p dist
ARCH=x86_64 "$appimagetool" "$appdir" "dist/${app_id}-${version}-x86_64.AppImage"
echo "AppImage creado: dist/${app_id}-${version}-x86_64.AppImage"
