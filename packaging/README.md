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
| `build-linux.sh` | Compila con Nuitka y saca `.deb`, `.rpm`, `.tar.gz` y AppImage de una sola distribución |
| `build-macos.sh` | Compila con Nuitka, crea el `.app` y el `.dmg` de macOS |
| `build-windows.ps1` | MSI y ZIP portable de Windows con Nuitka + WiX |
| `make_installer_art.py` | Arte del asistente (BMP de 24 bits) y RTF de la GPLv3 desde `LICENSE` |
| `compile-translations.ps1` | Compila los `.ts` en `.qm` antes de empaquetar |
| `requirements-build.txt` | Dependencias de compilación (Windows, Linux y macOS) |
| `../tools/make-icons.py` | Regenera los PNG, el `.ico` y los BMP desde el SVG |
| `../.github/workflows/build.yml` | Compila y publica Windows x64/ARM64, Linux x86_64/ARM64 y macOS |

La versión sale siempre de un único archivo, `VERSION`, en la raíz del proyecto. Una prueba
(`tests/test_packaging.py`) comprueba que coincide con `config.py` y con `pyproject.toml`.

## Regenerar los iconos

```bash
.venv/bin/python tools/make-icons.py
```

Escribe los PNG del `.deb`/AppImage y el `.ico` de Windows. Se hace con Qt, sin ImageMagick
ni `icotool`. Los BMP del antiguo instalador NSIS (`nsis-header.bmp` y `nsis-welcome.bmp`) ya
no se usan: el MSI genera los suyos con `make_installer_art.py`.

## Windows: alcance, licencia y arte

El MSI es un **único paquete para los dos alcances** (`Scope="perUserOrMachine"`). La primera
página del asistente pregunta «Only for me» o «Everyone on this computer» antes de que Windows
Installer busque la copia anterior, y fija `ALLUSERS` / `MSIINSTALLPERUSER` en consecuencia.
El registro usa `HKMU`, así que sigue al alcance elegido; una actualización conserva el suyo y
cambiar de alcance exige desinstalar primero. En instalaciones silenciosas el valor por defecto
es por usuario, y `ALLUSERS=1` instala para todos.

El asistente muestra la **GPLv3 completa** en la página de licencia. El RTF se genera desde
`LICENSE`, el mismo archivo que se instala como `LICENSE.txt`, para que no haya dos textos
legales distintos.

El arte tampoco es el genérico de WiX: `make_installer_art.py` dibuja desde el icono un BMP de
493×58 con el logo pequeño arriba a la derecha (`WixUIBannerBmp`) y un fondo de 493×312 con
panel de marca a la izquierda para Bienvenida y Final (`WixUIDialogBmp`). Se pueden regenerar
sin compilar nada:

```bash
python packaging/make_installer_art.py --out build/tmp/installer-art
```

`build-windows.ps1` los genera antes de `wix build` y pasa las tres rutas (`LicenseRtf`,
`BannerBmp`, `DialogBmp`) como variables `-d`. Como el compilador no está en el equipo de
desarrollo, la CI es la que valida el MSI real.

## Linux: `.deb`, `.rpm`, `.tar.gz` y AppImage

Un solo script compila con Nuitka y saca los cuatro paquetes de la misma distribución:

```bash
sudo apt install gcc patchelf dpkg-dev libegl1 libxcb-cursor0
python3 -m pip install -r packaging/requirements-build.txt
./packaging/build-linux.sh
sudo apt install ./dist/luciotech-service-manager_$(cat VERSION)_amd64.deb
sudo dnf install ./dist/luciotech-service-manager-$(cat VERSION)-x86_64.rpm
tar -xzf dist/luciotech-service-manager-$(cat VERSION)-linux-x86_64.tar.gz
./dist/luciotech-service-manager-$(cat VERSION)-x86_64.AppImage
```

`appimagetool` y `nfpm` se descargan solos, con versión y SHA256 fijos, si no están en
`PATH` o no se pasan en `APPIMAGETOOL` / `NFPM`. Para ARM64: `ARCH=aarch64 ./packaging/build-linux.sh`
(o directamente en un runner ARM, donde `uname -m` ya devuelve `aarch64`).

El programa lleva su **propio intérprete**, no un entorno virtual copiado: los binarios de un
`.venv` guardan la ruta absoluta donde se crearon y dejan de funcionar en cuanto el paquete se
mueve. Ese era el fallo del primer AppImage, que solo arrancaba en la máquina que lo compiló.

Las dependencias de Qt que sí son del sistema se declaran en `Depends` del `.deb`
(`libxcb-cursor0`, `libegl1`, `libgl1`, `libfontconfig1`). Antes de publicar conviene pasar
`lintian` al paquete y revisar su contenido:

```bash
lintian dist/luciotech-service-manager_$(cat VERSION)_amd64.deb
dpkg-deb -c dist/luciotech-service-manager_$(cat VERSION)_amd64.deb | head
```

## macOS: `.app` + `.dmg`

```bash
python3 -m pip install -r packaging/requirements-build.txt
./packaging/build-macos.sh
```

Nuitka genera un bundle `.app` (con `--macos-create-app-bundle`) y el script lo prueba con
`--smoke-test` antes de crear el DMG con `hdiutil`. El icono `.icns` se genera en el runner
con `sips`/`iconutil` desde los PNG del repositorio, así que no hay un binario opaco que
mantener.

Sin un **Developer ID** de Apple el DMG queda sin firmar ni notarizar: Gatekeeper pedirá
abrirlo con clic derecho ▸ Abrir la primera vez. La firma se puede añadir más adelante con
`--macos-sign-identity` y `--macos-sign-notarization`.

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

### Firma Authenticode (opcional, pero recomendada)

Un certificado de firma de código es una identidad digital emitida por una CA pública
(DigiCert, Sectigo, GlobalSign, Certum, SSL.com…). `signtool` firma el `.exe` y el `.msi`, y
Windows puede comprobar quién los publicó. No es un antivirus: es un **ancla de reputación**
para SmartScreen y para los motores que puntúan binarios desconocidos. Un certificado
**autofirmado no sirve** para esto: Windows lo trata igual que un archivo sin firmar.

Qué cambia con la firma y qué no:

- **Sí** desaparece el «Editor desconocido» del aviso de SmartScreen y del diálogo de UAC.
- **Sí** se puede construir reputación de SmartScreen con descargas sostenidas; el aviso azul
  se va retirando solo.
- **No** garantiza cero detecciones en VirusTotal. Un binario firmado con un certificado
  nuevo puede seguir puntuando raro hasta que acumule reputación.

Desde junio de 2023 el foro CA/B obliga a que la clave privada de un certificado OV/EV viva en
un **token FIPS 140-2 o un HSM en la nube**. Ya no se descarga un `.pfx` suelto: o llega en un
USB que hay que conectar, o se firma contra la nube de la CA. Esto es lo que decide la
viabilidad en CI, porque un runner de GitHub no tiene el USB enchufado.

| Opción | Coste | Firma en CI | Comentario |
|---|---|---|---|
| Certum Open Source (nube) | **49 €/año** | Sí, con SimplySign | La más barata; pensada para proyectos de código abierto como este |
| Certum Open Source (token) | 69 €/año | No, hay que firmar a mano | Mismo certificado, pero con USB |
| Certum Standard OV (nube) | desde 209 €/año | Sí | Uso comercial, no exige que el proyecto sea abierto |
| Certum EV (nube) | desde 379 €/año | Sí | Reputación SmartScreen inmediata |
| Otras CA (Sectigo, DigiCert, SSL.com) | 230–600 USD/año | Depende | Suelen ser más caras para un particular |
| Azure Artifact Signing | 9,99 USD/mes (5.000 firmas) | Sí | **No disponible desde Ecuador**, ver abajo |

**Azure Artifact Signing** (antes *Trusted Signing*) es la opción más cómoda en CI, pero tiene
restricción geográfica: las validaciones de identidad **individual** solo se aceptan en
**Estados Unidos y Canadá**, y las de **organización** solo en EE. UU., Canadá, Unión Europea,
Reino Unido, Australia, Nueva Zelanda, Japón, Corea del Sur, Singapur, Suiza, Noruega e Israel.
Ecuador no está en ninguna de las dos listas, así que para este proyecto queda descartada
salvo que se constituya una empresa en uno de esos países.

**Recomendación para este repositorio:** el proyecto es GPL-3.0 y se publica gratis, que es
exactamente el supuesto del certificado *Open Source* de Certum. Por 49 €/año en la nube se
firma el `.exe` y el MSI desde el propio equipo o desde un flujo aparte, sin comprar hardware.

Cómo se conecta cada opción con lo que ya hay:

- **`.pfx`** (certificados antiguos o exportables): se sube en base64 a `WINDOWS_CERTIFICATE` y
  la contraseña a `WINDOWS_CERTIFICATE_PASSWORD`. `sign-windows.ps1` lo importa y firma.
- **Azure Artifact Signing**: se configuran `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`,
  `AZURE_CLIENT_SECRET`, `AZURE_SIGNING_ENDPOINT`, `AZURE_SIGNING_ACCOUNT` y `AZURE_CERT_PROFILE`.
- **Certum SimplySign**: no está integrado en `sign-windows.ps1`; se firma con su propia
  herramienta (`SimplySign Desktop` o su CLI) después de compilar, o se firma el MSI a mano y
  se sube a la release. Para un proyecto que publica cada varias semanas es suficiente.

Para el `.pfx`, en PowerShell:

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("certificado.pfx")) | Set-Clipboard
```

y se pega como secreto del repositorio. **Nunca** se commitea el `.pfx` ni la contraseña.
Sin secretos, `sign-windows.ps1` avisa y genera los paquetes sin firmar; la compilación no
falla. Cuando el certificado esté configurado, se puede exigir firma válida con `-Required`.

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
| `windows` | Nuitka + WiX → MSI y ZIP x64; firma si hay secretos |
| `windows-smoke` | Instala el MSI x64 en silencio, arranca el programa y prueba el ZIP |
| `windows-arm64` | Lo mismo para Windows ARM64 en `windows-11-arm` |
| `windows-arm64-smoke` | Instala y arranca el MSI arm64 |
| `linux` | Nuitka → `.deb`, `.rpm`, `.tar.gz` y AppImage x86_64 |
| `linux-smoke` | Arranca el AppImage, el `.deb`, el `.tar.gz` y el `.rpm` |
| `linux-arm` | Los cuatro paquetes para aarch64 en `ubuntu-24.04-arm` |
| `linux-arm-smoke` | Arranca los cuatro paquetes aarch64 |
| `macos` | Nuitka → `.dmg` arm64 e Intel; prueba de arranque incluida |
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

### Revisar los artefactos en VirusTotal

Antes de anunciar una versión, sube el MSI y el ZIP portable a VirusTotal y anota el
resultado en el README (tabla de la sección Windows) con la fecha, el SHA-256 y el
enlace al informe. La página puede mostrar reglas comunitarias (YARA de importaciones
de la API de Windows, Sigma de creación de ejecutables) que **no son detecciones**:
explícalas en la nota para que nadie las confunda con un positivo. En la 0.1.1 el MSI
salió 0/60 y el ZIP 0/65 el 2026-12-04.

#### Reading a VirusTotal report (including the results that arrive late)

A VirusTotal report has two independent layers, and only the first one is the verdict:

| Layer | What it is | Counts toward the detection ratio? |
|---|---|---|
| Antivirus engines | Vendor signatures and ML models | Yes — this is the `x/60` figure |
| Crowdsourced YARA / Sigma | Community rules | No |

VirusTotal finishes the engine scan first and applies the community rules afterwards. The
YARA and Sigma tabs can therefore stay empty for minutes or hours and then fill in on a
report you already read. That is why a file can keep saying "No security vendors flagged this
file as malicious" while showing community-rule hits further down the page.

These were the two delayed rules on the 0.1.1 MSI:

- **Crowdsourced YARA — `Windows_API_Function` (InQuest Labs).** Flags imports of Windows API
  functions in an embedded executable. An MSI embeds the application's `.exe` and DLLs by
  definition, so a hit is expected. The rule's own description states that "when this
  signature alerts on an executable, it is not an indication of malicious behavior".
- **Crowdsourced Sigma — `Sysmon File Executable Creation Detected` (frack113), MEDIUM 1.**
  Matches a Sysmon event in which a PE file is written to disk — exactly what an installer
  does when it copies the app into `%LOCALAPPDATA%\Programs\LucioTechServiceManager`. The rule
  notes that hits on legitimate software mean the Sysmon configuration is too broad, not that
  the file is malicious.

Neither hit is actionable for a packaged application and neither changes the 0/60 result.
There is nothing to "clean up" in the build: both rules describe normal installer behaviour.

Before recording any report, compare its SHA-256 with `SHA256SUMS.txt`: a hash that is not in
that file is a local build, not the published release. Then note the date, the engine ratio,
the SHA-256 and the report link, and mention delayed community rules only so that the next
reader does not mistake them for a detection.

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

La compilación local sigue disponible si algún día se quiere hacer: en Windows está Nuitka
4.4.1 (en `.venv311`). El MSI se genera con WiX v5, que se instala como herramienta global de
.NET en la integración continua (`wix` no está instalado en este equipo). El camino normal es
GitHub Actions.
