#!/usr/bin/env bash
# Construye el .deb y el AppImage de Linux (§24).
#
# Uso, desde cualquier carpeta y con las dependencias de compilación instaladas:
#
#     APPIMAGETOOL=/ruta/appimagetool ./packaging/build-linux.sh
#
# Requisitos de compilación (no de ejecución):
#   - python3 con las dependencias de packaging/requirements-build.txt
#   - gcc, patchelf y dpkg-dev
#   - appimagetool (https://github.com/AppImage/appimagetool/releases)
#
# El programa se compila con Nuitka --standalone igual que en Windows: el paquete lleva su
# propio intérprete y sus bibliotecas, así que no depende del python3 del sistema. Copiar un
# entorno virtual no sirve: sus binarios guardan la ruta absoluta donde se creó y dejan de
# funcionar en cuanto el paquete se instala en otro sitio (era el fallo del AppImage
# anterior, que solo arrancaba en la máquina que lo compiló).
#
# Resultado en dist/: el .deb y el AppImage de la versión que dice VERSION.
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"

app_id=luciotech-service-manager

version="$(tr -d '[:space:]' < VERSION)"
[[ -n "$version" ]] || { echo "No se pudo leer la versión de VERSION" >&2; exit 1; }

python="${PYTHON:-python3}"
build_dir="$project_dir/build"
nuitka_output="$build_dir/nuitka"
dist_dir="$project_dir/dist"

appimagetool="${APPIMAGETOOL:-appimagetool}"
command -v "$appimagetool" >/dev/null 2>&1 || {
    echo "Falta appimagetool. Descárgalo y pásalo en APPIMAGETOOL=/ruta/appimagetool" >&2
    exit 1
}

mkdir -p "$build_dir" "$dist_dir"

# 1. Traducciones: si hay lrelease se recompila el .qm; si no, se usa el del repositorio.
if command -v lrelease >/dev/null 2>&1; then
    lrelease src/luciotech/ui/translations/luciotech_es.ts \
        -qm src/luciotech/ui/translations/luciotech_es.qm
else
    echo "Aviso: no hay lrelease; se usa el luciotech_es.qm ya compilado del repositorio." >&2
fi

# 2. Nuitka. --standalone deja el ejecutable junto a sus dependencias en main.dist/.
#    Las migraciones van con --include-raw-dir: Alembic las lee del disco y la variante
#    normal se salta los .py porque los considera código.
echo "Compilando con Nuitka $version ..."
PYTHONPATH="$project_dir/src" "$python" -m nuitka \
    --standalone \
    --assume-yes-for-downloads \
    --remove-output \
    --enable-plugin=pyqt6 \
    --include-package=luciotech \
    --include-data-dir=src/luciotech/ui/resources=luciotech/ui/resources \
    --include-data-dir=src/luciotech/ui/translations=luciotech/ui/translations \
    --include-raw-dir=src/luciotech/database/migrations=luciotech/database/migrations \
    --output-filename="$app_id" \
    --output-dir="$nuitka_output" \
    src/luciotech/main.py

app_dist="$(find "$nuitka_output" -maxdepth 2 -type d -name '*.dist' | head -n 1)"
[[ -n "$app_dist" ]] || { echo "Nuitka no dejó ninguna carpeta .dist en $nuitka_output" >&2; exit 1; }
echo "Distribución compilada: $app_dist"

# 3. Prueba de arranque antes de empaquetar: icono, traducciones, migraciones y base.
echo "Probando el arranque ..."
QT_QPA_PLATFORM=offscreen "$app_dist/$app_id" --smoke-test

# 4. .deb. El programa va a /usr/lib y /usr/bin apunta a él con un lanzador.
deb_stage="$build_dir/deb/${app_id}_${version}_amd64"
rm -rf "$build_dir/deb"
mkdir -p "$deb_stage/DEBIAN" \
    "$deb_stage/usr/bin" \
    "$deb_stage/usr/lib/$app_id" \
    "$deb_stage/usr/share/applications" \
    "$deb_stage/usr/share/metainfo" \
    "$deb_stage/usr/share/icons" \
    "$deb_stage/usr/share/doc/$app_id" \
    "$deb_stage/usr/share/man/man1"

cp -a "$app_dist/." "$deb_stage/usr/lib/$app_id/"
cat > "$deb_stage/usr/bin/$app_id" <<EOF
#!/bin/sh
exec /usr/lib/$app_id/$app_id "\$@"
EOF
chmod 755 "$deb_stage/usr/bin/$app_id"

cp -r packaging/icons/hicolor "$deb_stage/usr/share/icons/"
cp packaging/io.github.wachin.LucioTechServiceManager.desktop "$deb_stage/usr/share/applications/"
cp packaging/luciotech-service-manager.appdata.xml "$deb_stage/usr/share/metainfo/"
cp packaging/luciotech-service-manager.1 "$deb_stage/usr/share/man/man1/"
cp LICENSE "$deb_stage/usr/share/doc/$app_id/copyright"
gzip -9n "$deb_stage/usr/share/man/man1/luciotech-service-manager.1"

installed_size="$(du -sk "$deb_stage/usr/lib/$app_id" | cut -f1)"
cat > "$deb_stage/DEBIAN/control" <<EOF
Package: $app_id
Version: $version
Section: utils
Priority: optional
Architecture: amd64
Maintainer: Ing. Lucio <lucio@example.com>
Installed-Size: $installed_size
Depends: libxcb-cursor0, libxkbcommon-x11-0, libxkbcommon0, libegl1, libgl1, libfontconfig1
Recommends: qt6ct
Description: Recepcion, diagnostico y reparacion de equipos de un taller tecnico
 Aplicacion de escritorio para registrar la recepcion, el diagnostico, la reparacion y la
 entrega de los equipos que recibe un servicio tecnico. Funciona sin conexion y guarda los
 datos en el directorio del usuario.
EOF

cat > "$deb_stage/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
update-desktop-database -q /usr/share/applications 2>/dev/null || true
gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor 2>/dev/null || true
exit 0
EOF
chmod 755 "$deb_stage/DEBIAN/postinst"

dpkg-deb --root-owner-group --build "$deb_stage" "$dist_dir/${app_id}_${version}_amd64.deb"
echo "Paquete creado: $dist_dir/${app_id}_${version}_amd64.deb"

# 5. AppImage: la misma distribución dentro de un AppDir, con su escritorio, sus iconos y
#    los metadatos de AppStream (sin ellos appimagetool avisa y la tienda no la indexa).
appdir="$build_dir/${app_id}.AppDir"
rm -rf "$appdir"
mkdir -p "$appdir/usr/lib/$app_id" \
    "$appdir/usr/share/applications" \
    "$appdir/usr/share/metainfo" \
    "$appdir/usr/share/icons/hicolor" \
    "$appdir/usr/share/doc/$app_id"

cp -a "$app_dist/." "$appdir/usr/lib/$app_id/"
cp LICENSE "$appdir/usr/share/doc/$app_id/copyright"
cp -r packaging/icons/hicolor/. "$appdir/usr/share/icons/hicolor/"
cp packaging/io.github.wachin.LucioTechServiceManager.desktop "$appdir/"
cp packaging/io.github.wachin.LucioTechServiceManager.desktop "$appdir/usr/share/applications/"
cp packaging/luciotech-service-manager.appdata.xml "$appdir/usr/share/metainfo/"
cp "packaging/icons/hicolor/256x256/apps/$app_id.png" "$appdir/$app_id.png"
cp "packaging/icons/hicolor/256x256/apps/$app_id.png" "$appdir/.DirIcon"

cat > "$appdir/AppRun" <<EOF
#!/bin/sh
here="\$(dirname "\$(readlink -f "\$0")")"
exec "\$here/usr/lib/$app_id/$app_id" "\$@"
EOF
chmod 755 "$appdir/AppRun"

ARCH=x86_64 "$appimagetool" "$appdir" "$dist_dir/${app_id}-${version}-x86_64.AppImage"
echo "AppImage creado: $dist_dir/${app_id}-${version}-x86_64.AppImage"

echo ""
echo "Archivos publicables en ${dist_dir}:"
ls -1 "$dist_dir"
