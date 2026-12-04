# Empaquetado

Material para distribuir la aplicación sin que el usuario tenga que crear un entorno virtual
(§24 del ROADMAP). Nada de esto se ejecuta al usar el programa: son herramientas de
compilación.

## Qué hay aquí

| Archivo | Para qué |
|---|---|
| `io.github.wachin.LucioTechServiceManager.desktop` | Entrada del menú de aplicaciones (ID invertido, obligatorio para AppStream) |
| `luciotech-service-manager.appdata.xml` | Metadatos AppStream (software center) |
| `luciotech-service-manager.1` | Manual básico (`man luciotech-service-manager`) |
| `luciotech-service-manager.wxs` | Autoría del MSI de Windows (WiX v5) |
| `sign-windows.ps1` | Firma Authenticode opcional del ejecutable y del MSI |
| `icons/hicolor/<N>x<N>/apps/` | Iconos de 16 a 512 px |
| `icons/luciotech-service-manager.ico` | Icono de Windows (7 tamaños) |
| `build-linux.sh` | Compila con Nuitka y saca el `.deb` y el AppImage de una sola distribución |
| `build-windows.ps1` | MSI y ZIP portable de Windows con Nuitka + WiX |
| `compile-translations.ps1` | Compila los `.ts` en `.qm` antes de empaquetar |
| `requirements-build.txt` | Dependencias de compilación (Windows y Linux) |
| `../tools/make-icons.py` | Regenera los PNG, el `.ico` y los BMP desde el SVG |
| `../.github/workflows/build.yml` | Compila y publica las tres plataformas |

La versión sale siempre de un único archivo, `VERSION`, en la raíz del proyecto. Una prueba
(`tests/test_packaging.py`) comprueba que coincide con `config.py` y con `pyproject.toml`.

## Regenerar los iconos

```bash
.venv/bin/python tools/make-icons.py
```

Escribe los PNG del `.deb`/AppImage y el `.ico` de Windows. Se hace con Qt, sin ImageMagick
ni `icotool`. Los BMP del antiguo instalador NSIS ya no se usan: el MSI emplea los recursos
de la interfaz de WiX.

## Linux: `.deb` y AppImage

Un solo script compila con Nuitka y saca los dos paquetes de la misma distribución:

```bash
sudo apt install gcc patchelf dpkg-dev libegl1 libxcb-cursor0
python3 -m pip install -r packaging/requirements-build.txt
# appimagetool: https://github.com/AppImage/appimagetool/releases
APPIMAGETOOL=/ruta/appimagetool ./packaging/build-linux.sh
sudo apt install ./dist/luciotech-service-manager_0.1.0_amd64.deb
./dist/luciotech-service-manager-0.1.0-x86_64.AppImage
```

El programa lleva su **propio intérprete**, no un entorno virtual copiado: los binarios de un
`.venv` guardan la ruta absoluta donde se crearon y dejan de funcionar en cuanto el paquete se
mueve. Ese era el fallo del primer AppImage, que solo arrancaba en la máquina que lo compiló.

Las dependencias de Qt que sí son del sistema se declaran en `Depends` del `.deb`
(`libxcb-cursor0`, `libegl1`, `libgl1`, `libfontconfig1`). Antes de publicar conviene pasar
`lintian` al paquete y revisar su contenido:

```bash
lintian dist/luciotech-service-manager_0.1.0_amd64.deb
dpkg-deb -c dist/luciotech-service-manager_0.1.0_amd64.deb | head
```

## Windows: Nuitka + WiX/MSI

Se compila con **Nuitka**, no con PyInstaller, y se usa `--standalone` (una carpeta con el
`.exe` y sus dependencias) en lugar de `--onefile`: un único archivo que se extrae en `%TEMP%`
en cada arranque es el patrón que más falsos positivos genera.

El instalador pasó de NSIS a **WiX v5 (MSI)** en la versión 0.1.1. El EXE autocontenedor de
NSIS tenía un *overlay* grande y un único motor (Trapmine) lo marcaba con
`Malicious.moderate.ml.score` en la v0.1.0; los otros 67 motores lo daban por limpio. Un MSI
es un paquete estructurado, admite actualizaciones por `UpgradeCode` y se puede firmar con
Authenticode. Eso **no garantiza** cero detecciones: la firma es un ancla de reputación, no
una promesa de antivirus.

### Requisitos en la máquina que compila

- Python 3.10–3.14 con el entorno del proyecto instalado.
- **Visual Studio Build Tools** con MSVC (Nuitka lo necesita para compilar a C).
- **WiX v5**: `dotnet tool install --global wix --version 5.0.2` y
  `wix extension add -g WixToolset.UI.wixext/5.0.2`. Si falta, se genera el ZIP portable y se
  avisa; no se pierde la compilación.
- Firmar (opcional): un certificado de código público en `WINDOWS_CERTIFICATE` (PFX en base64)
  y `WINDOWS_CERTIFICATE_PASSWORD`, o Azure Trusted Signing. Sin secretos el script avisa y
  deja los archivos sin firmar. Ver `sign-windows.ps1`.
- Opcional: `lrelease` de Qt para recompilar las traducciones. Si no está, se usa el
  `luciotech_es.qm` que ya vive en `src/luciotech/ui/translations`.

### Compilar

```powershell
.\.venv\Scripts\python.exe -m pip install -r packaging\requirements-build.txt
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
LucioTechServiceManager-<versión>-windows-x64.msi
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

Alembic no importa los archivos de `versions/`: los lee del disco. Con `--include-data-dir`,
Nuitka se salta los `.py` porque los considera código de programa y solo copia el
`script.py.mako` (confirmado en el primer run de la CI). Los scripts usan
`--include-raw-dir` para copiar la carpeta **completa** en `luciotech\database\migrations`.
Sin eso, la aplicación instalada arranca pero no puede crear ni actualizar su base de datos.

Los iconos y los `.qm` se buscan desde el paquete (`luciotech.utils.paths.package_dir`) y no
desde `main.py`: al compilar, Nuitka convierte ese módulo en el ejecutable y su `__file__` cae
en la raíz de la distribución. Era la otra causa del fallo de arranque del primer run.

### Probar el paquete a mano

```powershell
# Instalación silenciosa del MSI (por usuario, sin UAC)
msiexec /i .\build\output\LucioTechServiceManager-<versión>-windows-x64.msi /qn /norestart
Start-Process "$env:LOCALAPPDATA\Programs\LucioTechServiceManager\luciotech-service-manager.exe" `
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
| `windows` | Nuitka + WiX → MSI y ZIP portable; firma si hay secretos |
| `windows-smoke` | Instala el MSI en silencio, arranca el programa y prueba el ZIP |
| `linux` | Nuitka → `.deb` y AppImage |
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

**La compilación completa no se ejecuta en el equipo de desarrollo**, pero GitHub Actions ya
la ha ejecutado. El primer run (`46782129828`) dejó el `.exe` y el AppImage construidos y
encontró cuatro problemas que ya están corregidos:

1. Las pruebas fallaban en Python 3.10–3.14 porque `tests/test_photos.py` usaba Pillow sin
   declararlo. Ahora genera el JPEG con Qt.
2. El ejecutable no encontraba el icono: `main.py` lo buscaba junto a su propio `__file__`,
   que en la distribución compilada cae fuera del paquete.
3. Alembic no encontraba `env.py`: `--include-data-dir` no copia `.py`.
4. El AppImage llevaba un `.venv` copiado, no reubicable; ahora se compila con Nuitka.

En el segundo run (`47143092414`) las cinco tandas de pruebas pasaron, la distribución
compilada arrancó y el `.deb` se construyó. El AppImage falló solo en la validación de
AppStream: el `.desktop` se llamaba `luciotech-service-manager.desktop` y `appstreamcli`
exige un ID invertido (`cid-desktopapp-is-not-rdns`). Se renombró a
`io.github.wachin.LucioTechServiceManager.desktop`, se igualó el `<id>` y el `<launchable>`
del AppData y se añadió `<developer_name>`.

Además, `install-qt-action` cambió el Python activo a 3.15 y Nuitka compiló con esa versión,
fuera del rango soportado. El workflow ahora fija 3.12 **después** de instalar Qt y hay una
prueba que impide volver a invertir el orden.

La compilación local sigue disponible si algún día se quiere hacer: en Windows están Nuitka
4.4.1 (en `.venv311`) y NSIS 3.13. El camino normal es GitHub Actions.
