# Empaquetado

Material para distribuir la aplicación sin que el usuario tenga que crear un entorno virtual
(§24 del ROADMAP). Nada de esto se ejecuta al usar el programa: son herramientas de
compilación.

## Qué hay aquí

| Archivo | Para qué |
|---|---|
| `luciotech-service-manager.desktop` | Entrada del menú de aplicaciones |
| `luciotech-service-manager.appdata.xml` | Metadatos AppStream (software center) |
| `luciotech-service-manager.1` | Manual básico (`man luciotech-service-manager`) |
| `luciotech-service-manager.nsi` | Plantilla del instalador de Windows (NSIS) |
| `icons/hicolor/<N>x<N>/apps/` | Iconos de 16 a 512 px |
| `icons/luciotech-service-manager.ico` | Icono de Windows (7 tamaños) |
| `icons/nsis-welcome.bmp`, `icons/nsis-header.bmp` | Imágenes del instalador NSIS |
| `build-deb.sh` | Paquete `.deb` autocontenido |
| `build-appimage.sh` | AppImage |
| `build-windows.ps1` | Instalador y ZIP portable de Windows con Nuitka + NSIS |
| `compile-translations.ps1` | Compila los `.ts` en `.qm` antes de empaquetar |
| `requirements-windows.txt` | Dependencias de compilación de Windows |
| `../tools/make-icons.py` | Regenera los PNG, el `.ico` y los BMP desde el SVG |
| `../.github/workflows/build.yml` | Compila y publica las tres plataformas |

La versión sale siempre de un único archivo, `VERSION`, en la raíz del proyecto. Una prueba
(`tests/test_packaging.py`) comprueba que coincide con `config.py` y con `pyproject.toml`.

## Regenerar los iconos

```bash
.venv/bin/python tools/make-icons.py
```

Escribe los PNG del `.deb`/AppImage, el `.ico` de Windows y los dos BMP del instalador. Se
hace con Qt, sin ImageMagick ni `icotool`.

## Debian y derivados

```bash
sudo apt install python3-venv dpkg-dev
./packaging/build-deb.sh
sudo apt install ./dist/luciotech-service-manager_0.1.0_amd64.deb
```

El paquete lleva su propio entorno virtual en `/opt/luciotech-service-manager/venv`, así que
no hace falta instalar PyQt6 con `pip` en el sistema. Las dependencias de Qt que sí son del
sistema se declaran en `Depends` (`libxcb-cursor0`, `libxkbcommon-x11-0`, `libegl1`,
`libgl1`).

Comprobaciones recomendadas antes de publicar:

```bash
lintian dist/luciotech-service-manager_0.1.0_amd64.deb
dpkg-deb -c dist/luciotech-service-manager_0.1.0_amd64.deb | head
```

## AppImage

```bash
# appimagetool: https://github.com/AppImage/appimagetool/releases
APPIMAGETOOL=/ruta/appimagetool ./packaging/build-appimage.sh
chmod +x dist/luciotech-service-manager-0.1.0-x86_64.AppImage
./dist/luciotech-service-manager-0.1.0-x86_64.AppImage
```

## Windows: Nuitka + NSIS

Se compila con **Nuitka**, no con PyInstaller. Nuitka traduce el código a C y lo compila con
MSVC: el ejecutable resultante se parece menos a los binarios que imitan los virus y por eso
los antivirus lo marcan menos. Además arranca más rápido y no se descomprime en cada
ejecución.

Se usa `--standalone` (una carpeta con el `.exe` y sus dependencias) en lugar de `--onefile`
por el mismo motivo: un único archivo que se extrae en `%TEMP%` en cada arranque es
justamente el patrón que más falsos positivos genera.

### Requisitos en la máquina que compila

- Python 3.10–3.14 con el entorno del proyecto instalado.
- **Visual Studio Build Tools** con MSVC (Nuitka lo necesita para compilar a C).
- **NSIS**: `choco install nsis` o el instalador de SourceForge. Si falta, se genera el ZIP
  portable y se avisa; no se pierde la compilación.
- Opcional: `lrelease` de Qt para recompilar las traducciones. Si no está, se usa el
  `luciotech_es.qm` que ya vive en `src/luciotech/ui/translations`.

### Compilar

```powershell
.\.venv\Scripts\python.exe -m pip install -r packaging\requirements-windows.txt
.\packaging\build-windows.ps1
```

El script elige solo el intérprete y el compilador:

- **Intérprete**: `.venv\Scripts\python.exe`, o cualquiera de los `.venvNNN` del proyecto; en la
  CI, el `python` del sistema. Se puede forzar con `-PythonExe`.
- **Compilador**: MSVC si hay Visual Studio Build Tools con la carga de trabajo de C++ (es lo que
  hay en la CI); si no, MinGW64, que Nuitka descarga la primera vez. Se puede saltar la prueba
  de arranque con `-SkipSmokeTest`.

La compilación es **pesada**: Nuitka compila PyQt6 y todo lo que arrastra a C, así que la
primera vez tarda entre 10 y 20 minutos y deja cientos de MB en `build\`. Por eso el camino
normal es dejar que lo haga GitHub Actions.

Resultado en `build\output\`:

```text
LucioTechServiceManager-<versión>-setup.exe
LucioTechServiceManager-<versión>-Windows-x64-portable.zip
```

El script, antes de empaquetar, arranca el `.exe` recién compilado con `--smoke-test`. Si el
programa no arranca, la compilación falla en ese punto y no se publica nada roto.

### Qué es `--smoke-test`

Es una comprobación de cuatro cosas que suelen romperse al empaquetar: que el icono esté, que
el `.qm` de español se cargue, que Alembic encuentre y aplique las migraciones y que la base
de datos quede creada. Se ejecuta sin pantalla (`QT_QPA_PLATFORM=offscreen`) y contra una base
temporal, así que no toca los datos de nadie.

Como el `.exe` se compila sin consola, el resultado se escribe también en
`%TEMP%\luciotech-smoke-test.txt`; ese archivo es lo que se lee cuando algo falla.

### Por qué las migraciones van como datos

Alembic no importa los archivos de `versions/`: los lee del disco. Dentro de un ejecutable de
Nuitka esos `.py` no existen como archivos, así que el script los copia con
`--include-data-dir` a `luciotech\database\migrations`. Sin eso, la aplicación instalada
arrancaría pero no podría crear su base de datos.

### Probar el paquete a mano

```powershell
# Instalación silenciosa en una carpeta temporal
$installDir = "$PWD\build\installed-test"
.\build\output\LucioTechServiceManager-<versión>-setup.exe /S /D=$installDir
Start-Process "$installDir\LucioTechServiceManager\luciotech-service-manager.exe" `
    -ArgumentList "--smoke-test" -Wait -PassThru
Get-Content "$env:TEMP\luciotech-smoke-test.txt"

# ZIP portable
Expand-Archive .\build\output\LucioTechServiceManager-<versión>-Windows-x64-portable.zip `
    -DestinationPath .\build\portable-test
.\build\portable-test\LucioTechServiceManager\luciotech-service-manager.exe --smoke-test
```

El instalador es **por usuario**: instala en `%LOCALAPPDATA%\Programs\LucioTechServiceManager`
y no pide permisos de administrador. El desinstalador borra solo lo que instaló; la base de
datos, las fotos y los respaldos de `%APPDATA%\luciotech-service-manager` se conservan a
propósito, porque son del taller.

## Integración continua

`.github/workflows/build.yml` compila y prueba en cada push, y publica cuando se empuja una
etiqueta `v*`:

| Trabajo | Qué hace |
|---|---|
| `tests` | Suite completa en Python 3.10, 3.11, 3.12, 3.13 y 3.14 |
| `windows` | Nuitka + NSIS → instalador y ZIP portable |
| `windows-smoke` | Instala en silencio, arranca el programa y prueba el ZIP |
| `linux` | `.deb` y AppImage |
| `linux-smoke` | Arranca el AppImage y el `.deb` instalado |
| `release` | Aplana los artefactos, escribe un único `SHA256SUMS.txt` y publica |

### Un solo `SHA256SUMS.txt`

Cada trabajo de compilación sube **solo sus ejecutables**, nunca un archivo de checksums: si
cada plataforma publicara el suyo, al aplanar los artefactos se sobrescribirían entre sí. El
trabajo de `release` los junta en una carpeta plana y calcula un único archivo:

```yaml
- uses: actions/download-artifact@v4
  with:
    path: artifacts
    merge-multiple: true

- name: Escribir los checksums de la release
  shell: bash
  working-directory: artifacts
  run: sha256sum -- * | tee SHA256SUMS.txt
```

`working-directory: artifacts` hace que el archivo tenga nombres simples (`luciotech-...deb`,
no `./luciotech-linux/luciotech-...deb`), que es lo que el usuario tiene en su carpeta al
descargar. `sha256sum -c SHA256SUMS.txt` funciona entonces sin tocar nada.

Una prueba de regresión (`test_the_release_job_flattens_and_writes_a_single_checksum_file`)
falla si alguien vuelve a añadir un checksum por plataforma o cambia esas líneas.

## Estado

Los metadatos, el instalador y los scripts se validan con pruebas automáticas
(`tests/test_packaging.py` y `tests/test_smoke_test.py`).

**La compilación completa no se ha ejecutado en el equipo de desarrollo.** El 2026-12-01 se
instalaron Nuitka 4.4.1 (en `.venv311`) y NSIS 3.13, y se lanzó el script: Nuitka aceptó todas
las opciones —incluidos los tres `--include-data-dir`, el icono y los metadatos— y empezó a
compilar, pero el proceso se detuvo a propósito porque compilar PyQt6 con Nuitka tarda mucho y
ocupa cientos de MB. No llegó a producirse ningún ejecutable ni quedó nada en `build\`.

Por eso **la primera compilación real la hace GitHub Actions** en el primer push. Conviene
revisar los registros de los trabajos `windows` y `linux`; en Linux, pasar además `lintian` al
`.deb`. Si algún día se quiere compilar en Windows, ya están las herramientas: basta con
`.\packaging\build-windows.ps1`.
