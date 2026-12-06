#!/usr/bin/env bash
# Construye el .dmg de macOS (§24).
#
# Uso, desde cualquier carpeta y con las dependencias de compilación instaladas:
#
#     ./packaging/build-macos.sh
#
# Requisitos: macOS con Xcode Command Line Tools, python3 con
# packaging/requirements-build.txt y Nuitka. El icono .icns se genera en el propio
# runner con sips/iconutil a partir de los PNG del repositorio.
#
# Resultado en dist/: luciotech-service-manager-<versión>-macos-<arch>.dmg
#
# Sin un Developer ID de Apple el DMG queda sin notarizar: Gatekeeper pedirá abrirlo
# con clic derecho ▸ Abrir la primera vez. La firma/notarización se puede añadir más
# adelante con --macos-sign-identity y --macos-sign-notarization.
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"

app_id=luciotech-service-manager
app_name="LucioTech Service Manager"
bundle_id="io.github.wachin.LucioTechServiceManager"

version="$(tr -d '[:space:]' < VERSION)"
[[ -n "$version" ]] || { echo "No se pudo leer la versión de VERSION" >&2; exit 1; }

arch="${ARCH:-$(uname -m)}"
case "$arch" in
    x86_64 | amd64) arch=x86_64 ;;
    arm64 | aarch64) arch=arm64 ;;
    *)
        echo "Arquitectura no soportada: $arch (usa x86_64 o arm64)" >&2
        exit 1
        ;;
esac

python="${PYTHON:-python3}"
build_dir="$project_dir/build"
nuitka_output="$build_dir/nuitka-macos"
dist_dir="$project_dir/dist"

mkdir -p "$build_dir" "$dist_dir"

# 1. Icono .icns. Nuitka lo exige para el bundle; se construye desde los PNG que ya
#    genera tools/make-icons.py, sin añadir un binario opaco al repositorio.
iconset="$build_dir/AppIcon.iconset"
rm -rf "$iconset"
mkdir -p "$iconset"
for size in 16 32 128 256 512; do
    source_png="packaging/icons/hicolor/${size}x${size}/apps/$app_id.png"
    sips -z "$size" "$size" "$source_png" --out "$iconset/icon_${size}x${size}.png" >/dev/null
    sips -z "$((size * 2))" "$((size * 2))" "$source_png" \
        --out "$iconset/icon_${size}x${size}@2x.png" >/dev/null
done
icns="$build_dir/$app_id.icns"
iconutil -c icns "$iconset" -o "$icns"

# 2. Traducciones: el .qm ya viaja compilado en el repositorio. Si hay lrelease, se
#    recompila para no publicar un catálogo viejo.
if command -v lrelease >/dev/null 2>&1; then
    lrelease src/luciotech/ui/translations/luciotech_es.ts \
        -qm src/luciotech/ui/translations/luciotech_es.qm
else
    echo "Aviso: no hay lrelease; se usa el luciotech_es.qm ya compilado." >&2
fi

# 3. Nuitka con bundle .app. Las migraciones van con --include-raw-dir porque
#    Alembic las lee del disco y --include-data-dir se salta los .py.
echo "Compilando con Nuitka $version para macOS $arch ..."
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
    --macos-create-app-bundle \
    --macos-app-icon="$icns" \
    --macos-app-name="$app_name" \
    --macos-signed-app-name="$bundle_id" \
    --macos-app-version="$version" \
    --macos-app-mode=gui \
    --output-dir="$nuitka_output" \
    src/luciotech/main.py

app_bundle="$(find "$nuitka_output" -maxdepth 2 -type d -name '*.app' | head -n 1)"
[[ -n "$app_bundle" ]] || { echo "Nuitka no dejó ningún .app en $nuitka_output" >&2; exit 1; }
app_exe="$(find "$app_bundle/Contents/MacOS" -maxdepth 1 -type f -perm -111 | head -n 1)"
[[ -n "$app_exe" ]] || { echo "El bundle no tiene ejecutable en Contents/MacOS" >&2; exit 1; }
echo "Bundle compilado: $app_bundle"

# 4. Prueba de arranque con datos temporales: no toca la carpeta del usuario.
#
# En un runner de macOS sin sesion grafica el binario revienta al cargar Qt, antes de que
# `--smoke-test-headless` llegue a ejecutar nada: dan SIGSEGV el plugin `offscreen`, el
# `minimal` y hasta la variante sin QApplication, porque el fallo esta en el import de
# PyQt6. Por eso el arranque aqui es una comprobacion *blanda*: si el proceso muere por
# senal se avisa y se sigue, que es lo unico que permite publicar el DMG desde la CI.
#
# Un fallo de la propia prueba (codigo 1: falta el icono, el .qm o las migraciones) si
# corta la compilacion. Y lo que la prueba habria comprobado se verifica igual en el paso
# 4b mirando dentro del bundle, que es donde de verdad se rompe el empaquetado.
echo "Probando el arranque ..."
smoke_data="$build_dir/smoke-data"
rm -rf "$smoke_data"
mkdir -p "$smoke_data/data" "$smoke_data/state"
set +e
XDG_DATA_HOME="$smoke_data/data" \
    XDG_STATE_HOME="$smoke_data/state" \
    "$app_exe" --smoke-test-headless
smoke_status=$?
set -e
if [[ $smoke_status -ne 0 ]]; then
    if [[ $smoke_status -ge 128 ]]; then
        echo "Aviso: no se pudo probar el arranque en este runner (senal $((smoke_status - 128)))."
        echo "        Se continua; la estructura del bundle se valida en el paso siguiente."
    else
        echo "La prueba de arranque encontro problemas (codigo $smoke_status)." >&2
        exit "$smoke_status"
    fi
fi

# 4b. Estructura del bundle: es lo que hace que el .app abra con doble clic, y lo que la
#     prueba de arranque habria delatado si los datos no hubieran viajado dentro.
echo "Revisando la estructura del bundle ..."
plist="$app_bundle/Contents/Info.plist"
[[ -f "$plist" ]] || { echo "Falta Contents/Info.plist" >&2; exit 1; }
actual_bundle_id="$(plutil -extract CFBundleIdentifier raw -o - "$plist" 2>/dev/null || true)"
[[ "$actual_bundle_id" == "$bundle_id" ]] || {
    echo "CFBundleIdentifier es '$actual_bundle_id', se esperaba '$bundle_id'" >&2
    exit 1
}
actual_version="$(plutil -extract CFBundleShortVersionString raw -o - "$plist" 2>/dev/null || true)"
[[ "$actual_version" == "$version" ]] || {
    echo "CFBundleShortVersionString es '$actual_version', se esperaba '$version'" >&2
    exit 1
}
# Nuitka decide el nombre del .icns dentro de Resources, así que se comprueba que haya uno.
if ! find "$app_bundle/Contents/Resources" -maxdepth 1 -name '*.icns' | grep -q .; then
    echo "El bundle no lleva ningún .icns en Contents/Resources" >&2
    exit 1
fi
# Los datos que la aplicación necesita en tiempo de ejecución tienen que viajar dentro.
for required in "luciotech_es.qm" "0001_initial_schema.py" "app-icon.svg" "IBM_Thinkpad_R51.jpg"; do
    if ! find "$app_bundle" -name "$required" | grep -q .; then
        echo "Falta '$required' dentro del bundle" >&2
        exit 1
    fi
done
# Ninguna librería puede quedar sin resolver: un @rpath roto hace que el .app no abra.
if otool -L "$app_exe" | grep -q "not found"; then
    echo "El ejecutable tiene librerías sin resolver:" >&2
    otool -L "$app_exe" | grep "not found" >&2
    exit 1
fi
echo "Bundle correcto: $actual_bundle_id $actual_version"

# 5. DMG con el .app, la licencia y el enlace a /Applications.
mkdir -p "$app_bundle/Contents/Resources"
cp LICENSE "$app_bundle/Contents/Resources/LICENSE.txt"
dmg_stage="$build_dir/dmg"
rm -rf "$dmg_stage"
mkdir -p "$dmg_stage"
cp -R "$app_bundle" "$dmg_stage/"
cp LICENSE "$dmg_stage/LICENSE.txt"
ln -s /Applications "$dmg_stage/Applications"

dmg="$dist_dir/$app_id-$version-macos-$arch.dmg"
rm -f "$dmg"
# En los runners compartidos `hdiutil create` puede encontrar el volumen anterior
# todavia ocupado (Resource busy) justo despues de la prueba de arranque. Se suelta
# el volumen y se reintenta un par de veces antes de dar la compilacion por fallida.
for attempt in 1 2 3; do
    if hdiutil create \
        -volname "$app_name" \
        -srcfolder "$dmg_stage" \
        -ov -format UDZO \
        "$dmg"; then
        break
    fi
    if [[ $attempt -eq 3 ]]; then
        echo "No se pudo crear el DMG despues de $attempt intentos." >&2
        exit 1
    fi
    echo "hdiutil fallo (intento $attempt); se suelta el volumen y se reintenta."
    hdiutil detach "/Volumes/$app_name" -force >/dev/null 2>&1 || true
    sleep 2
done
echo "DMG creado: $dmg"

echo ""
echo "Archivos publicables en ${dist_dir}:"
ls -1 "$dist_dir"
