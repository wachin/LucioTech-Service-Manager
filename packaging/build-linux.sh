#!/usr/bin/env bash
# Construye los paquetes de Linux: .deb, .rpm, .tar.gz y AppImage (§24).
#
# Uso, desde cualquier carpeta y con las dependencias de compilación instaladas:
#
#     ./packaging/build-linux.sh
#     ARCH=aarch64 ./packaging/build-linux.sh
#
# Requisitos de compilación (no de ejecución):
#   - python3 con las dependencias de packaging/requirements-build.txt
#   - gcc, patchelf, dpkg-dev, tar y curl
#   - appimagetool y nfpm se descargan solos, con versión y SHA256 fijos, si no
#     están en PATH o no se pasan en APPIMAGETOOL / NFPM.
#
# El programa se compila con Nuitka --standalone igual que en Windows: el paquete lleva su
# propio intérprete y sus bibliotecas, así que no depende del python3 del sistema. Copiar un
# entorno virtual no sirve: sus binarios guardan la ruta absoluta donde se creó y dejan de
# funcionar en cuanto el paquete se instala en otro sitio.
#
# Resultado en dist/: los cuatro paquetes de la versión que dice VERSION.
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"

app_id=luciotech-service-manager

version="$(tr -d '[:space:]' < VERSION)"
[[ -n "$version" ]] || { echo "No se pudo leer la versión de VERSION" >&2; exit 1; }

# Arquitectura del paquete. En la CI, el runner ARM ya devuelve aarch64; el nombre
# explícito permite compilar también desde un x86_64 con un runner distinto.
arch="${ARCH:-$(uname -m)}"
case "$arch" in
    x86_64 | amd64)
        arch=x86_64
        deb_arch=amd64
        ;;
    aarch64 | arm64)
        arch=aarch64
        deb_arch=arm64
        ;;
    *)
        echo "Arquitectura no soportada: $arch (usa x86_64 o aarch64)" >&2
        exit 1
        ;;
esac

python="${PYTHON:-python3}"
build_dir="$project_dir/build"
nuitka_output="$build_dir/nuitka"
dist_dir="$project_dir/dist"
tools_dir="$build_dir/tools"

mkdir -p "$build_dir" "$dist_dir" "$tools_dir"

fetch_verified() {
    # fetch_verified <url> <sha256> <destino>
    local url="$1" sha="$2" target="$3"
    if [[ -f "$target" ]]; then
        printf '%s  %s\n' "$sha" "$target" | sha256sum -c - >/dev/null
        return 0
    fi
    local download="$target.download"
    curl --proto '=https' -fsSL -o "$download" "$url"
    printf '%s  %s\n' "$sha" "$download" | sha256sum -c -
    mv "$download" "$target"
}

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
echo "Compilando con Nuitka $version para $arch ..."
PYTHONPATH="$project_dir/src" "$python" -m nuitka \
    --standalone \
    --assume-yes-for-downloads \
    --remove-output \
    --enable-plugin=pyqt6 \
    --include-package=luciotech \
    --include-data-dir=src/luciotech/ui/resources=luciotech/ui/resources \
    --include-data-dir=src/luciotech/ui/translations=luciotech/ui/translations \
    --include-data-dir=src/luciotech/demo/photos=luciotech/demo/photos \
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

# 4. Árbol común para .deb, .rpm y .tar.gz. El programa va a /usr/lib y /usr/bin
#    apunta a él con un lanzador.
deb_stage="$build_dir/deb/${app_id}_${version}_${deb_arch}"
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

# 5. .tar.gz: el mismo árbol FHS, sin instalador. Sirve para cualquier distribución
#    y para inspeccionar el paquete antes de instalarlo.
tar_root="$build_dir/tar/$app_id-$version-linux-$arch"
rm -rf "$build_dir/tar"
mkdir -p "$tar_root"
cp -a "$deb_stage/usr" "$tar_root/"
cp LICENSE "$tar_root/"
tar -C "$build_dir/tar" -czf "$dist_dir/$app_id-$version-linux-$arch.tar.gz" "$(basename "$tar_root")"
echo "Paquete creado: $dist_dir/$app_id-$version-linux-$arch.tar.gz"

# 6. .deb.
installed_size="$(du -sk "$deb_stage/usr/lib/$app_id" | cut -f1)"
cat > "$deb_stage/DEBIAN/control" <<EOF
Package: $app_id
Version: $version
Section: utils
Priority: optional
Architecture: $deb_arch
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

dpkg-deb --root-owner-group --build "$deb_stage" "$dist_dir/${app_id}_${version}_${deb_arch}.deb"
echo "Paquete creado: $dist_dir/${app_id}_${version}_${deb_arch}.deb"

# 7. .rpm con nfpm. No hace falta rpmbuild ni una distribución RPM: nfpm escribe el
#    paquete desde el mismo árbol que el .deb. Se descarga una versión fija y se
#    verifica su SHA256 para que el paquete no cambie sin querer.
nfpm="${NFPM:-}"
if [[ -z "$nfpm" ]]; then
    if command -v nfpm >/dev/null 2>&1; then
        nfpm="$(command -v nfpm)"
    else
        nfpm_version=2.49.0
        # nfpm llama arm64 a la arquitectura que Debian llama arm64 y uname aarch64.
        case "$arch" in
            x86_64)
                nfpm_arch=x86_64
                nfpm_sha=2afaa5ffb5e3493402e31e7c67a5a1fb42133e3f66fc315ca0051934125561c7
                ;;
            aarch64)
                nfpm_arch=arm64
                nfpm_sha=d4eee71839e92c68cbd3b101640bad32d2856fc551acae0635be9118e48c9d9c
                ;;
        esac
        nfpm_tar="$tools_dir/nfpm_${nfpm_version}_Linux_${nfpm_arch}.tar.gz"
        fetch_verified \
            "https://github.com/goreleaser/nfpm/releases/download/v${nfpm_version}/nfpm_${nfpm_version}_Linux_${nfpm_arch}.tar.gz" \
            "$nfpm_sha" "$nfpm_tar"
        nfpm_dir="$tools_dir/nfpm-$nfpm_version-$arch"
        rm -rf "$nfpm_dir"
        mkdir -p "$nfpm_dir"
        tar -xzf "$nfpm_tar" -C "$nfpm_dir" nfpm
        nfpm="$nfpm_dir/nfpm"
    fi
fi

cat > "$build_dir/nfpm.yaml" <<EOF
name: $app_id
arch: $deb_arch
platform: linux
version: $version
version_schema: semver
release: 1
section: utils
priority: optional
maintainer: Ing. Lucio <lucio@example.com>
vendor: Ing. Lucio
homepage: https://github.com/wachin/LucioTech-Service-Manager
license: GPL-3.0-or-later
description: |
  Recepcion, diagnostico y reparacion de equipos de un taller tecnico.
  Aplicacion de escritorio sin conexion que guarda los datos en el directorio del usuario.
contents:
  - src: $deb_stage/usr/bin/$app_id
    dst: /usr/bin/$app_id
    file_info:
      mode: 0755
  - src: $deb_stage/usr/lib/$app_id
    dst: /usr/lib/$app_id
    type: tree
  - src: $deb_stage/usr/share
    dst: /usr/share
    type: tree
EOF
"$nfpm" package -f "$build_dir/nfpm.yaml" -p rpm \
    -t "$dist_dir/${app_id}-${version}-${arch}.rpm"
echo "Paquete creado: $dist_dir/${app_id}-${version}-${arch}.rpm"

# 8. AppImage: la misma distribución dentro de un AppDir, con su escritorio, sus iconos
#    y los metadatos de AppStream. appimagetool y el runtime se descargan con versión y
#    SHA256 fijos; así el resultado no depende de lo que haya en PATH.
appimagetool="${APPIMAGETOOL:-}"
if [[ -z "$appimagetool" ]]; then
    appimagetool_version=1.9.1
    case "$arch" in
        x86_64) appimagetool_sha=ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0 ;;
        aarch64) appimagetool_sha=f0837e7448a0c1e4e650a93bb3e85802546e60654ef287576f46c71c126a9158 ;;
    esac
    appimagetool="$tools_dir/appimagetool-$appimagetool_version-$arch.AppImage"
    fetch_verified \
        "https://github.com/AppImage/appimagetool/releases/download/$appimagetool_version/appimagetool-$arch.AppImage" \
        "$appimagetool_sha" "$appimagetool"
    chmod 755 "$appimagetool"
fi

appimage_runtime="${APPIMAGE_RUNTIME:-}"
if [[ -z "$appimage_runtime" ]]; then
    runtime_version=20251108
    case "$arch" in
        x86_64) runtime_sha=2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d ;;
        aarch64) runtime_sha=00cbdfcf917cc6c0ff6d3347d59e0ca1f7f45a6df1a428a0d6d8a78664d87444 ;;
    esac
    appimage_runtime="$tools_dir/appimage-runtime-$runtime_version-$arch"
    fetch_verified \
        "https://github.com/AppImage/type2-runtime/releases/download/$runtime_version/runtime-$arch" \
        "$runtime_sha" "$appimage_runtime"
fi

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

ARCH="$arch" APPIMAGE_EXTRACT_AND_RUN=1 "$appimagetool" \
    --runtime-file "$appimage_runtime" \
    "$appdir" "$dist_dir/${app_id}-${version}-${arch}.AppImage"
echo "AppImage creado: $dist_dir/${app_id}-${version}-${arch}.AppImage"

echo ""
echo "Archivos publicables en ${dist_dir}:"
ls -1 "$dist_dir"
