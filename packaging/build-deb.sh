#!/usr/bin/env bash
# Construye un .deb autocontenido (§24).
#
# Uso, desde la raíz del proyecto y en Debian/Ubuntu/MX Linux:
#
#     ./packaging/build-deb.sh
#
# Requisitos de compilación (no de ejecución):
#   sudo apt install python3-venv dpkg-dev
#
# El paquete lleva su propio entorno virtual en /opt/luciotech-service-manager/venv, así que
# el usuario final no instala PyQt6 con pip. Las dependencias de sistema de Qt se declaran en
# el campo Depends.
#
# NOTA: este script no se ha podido ejecutar en el equipo de desarrollo (Windows). La primera
# compilación real debe hacerse en una máquina Debian y revisarse el resultado con `lintian`.
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"

version="$(tr -d '[:space:]' < VERSION)"
[[ -n "$version" ]] || { echo "No se pudo leer la versión de VERSION" >&2; exit 1; }

app_id=luciotech-service-manager
build_dir="build/deb"
stage="$build_dir/${app_id}_${version}_amd64"
prefix="$stage/opt/$app_id"

rm -rf "$build_dir"
mkdir -p "$prefix" "$stage/DEBIAN" \
    "$stage/usr/bin" \
    "$stage/usr/share/applications" \
    "$stage/usr/share/metainfo" \
    "$stage/usr/share/doc/$app_id" \
    "$stage/usr/share/man/man1" \
    dist

# 1. Entorno virtual con las dependencias dentro del paquete.
python3 -m venv "$prefix/venv"
"$prefix/venv/bin/python" -m pip install --upgrade pip >/dev/null
"$prefix/venv/bin/python" -m pip install -r requirements.txt
"$prefix/venv/bin/python" -m pip install --no-deps .

# 2. Lanzador en /usr/bin.
cat > "$stage/usr/bin/$app_id" <<EOF
#!/bin/sh
exec /opt/$app_id/venv/bin/$app_id "\$@"
EOF
chmod 755 "$stage/usr/bin/$app_id"

# 3. Iconos, escritorio, metadatos, licencia y manual.
cp -r packaging/icons/hicolor "$stage/usr/share/icons/"
cp packaging/luciotech-service-manager.desktop "$stage/usr/share/applications/"
cp packaging/luciotech-service-manager.appdata.xml "$stage/usr/share/metainfo/"
cp packaging/luciotech-service-manager.1 "$stage/usr/share/man/man1/"
cp LICENSE "$stage/usr/share/doc/$app_id/copyright"
gzip -9n "$stage/usr/share/man/man1/luciotech-service-manager.1"

installed_size="$(du -sk "$prefix" | cut -f1)"
cat > "$stage/DEBIAN/control" <<EOF
Package: $app_id
Version: $version
Section: utils
Priority: optional
Architecture: amd64
Maintainer: Ing. Lucio <lucio@example.com>
Installed-Size: $installed_size
Depends: libxcb-cursor0, libxkbcommon-x11-0, libegl1, libgl1
Recommends: qt6ct
Description: Recepcion, diagnostico y reparacion de equipos de un taller tecnico
 Aplicacion de escritorio para registrar la recepcion, el diagnostico, la reparacion y la
 entrega de los equipos que recibe un servicio tecnico. Funciona sin conexion y guarda los
 datos en el directorio del usuario.
EOF

cat > "$stage/DEBIAN/postinst" <<EOF
#!/bin/sh
set -e
update-desktop-database -q /usr/share/applications 2>/dev/null || true
gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor 2>/dev/null || true
exit 0
EOF
chmod 755 "$stage/DEBIAN/postinst"

dpkg-deb --root-owner-group --build "$stage" "dist/${app_id}_${version}_amd64.deb"
echo "Paquete creado: dist/${app_id}_${version}_amd64.deb"
