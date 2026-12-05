# Construye los paquetes de Windows con Nuitka y WiX v5 (seccion 24 del ROADMAP).
#
# Uso, desde cualquier carpeta y con el entorno virtual del proyecto ya instalado:
#
#     powershell -NoProfile -ExecutionPolicy Bypass -File .\packaging\build-windows.ps1
#
# Requisitos de compilacion (solo en la maquina que empaqueta):
#   - Visual Studio Build Tools con MSVC (Nuitka lo usa para compilar a C).
#   - WiX v5 (dotnet tool install --global wix --version 5.0.2). Si no esta, se
#     genera el ZIP portable y se avisa, como antes ocurria con NSIS.
#   - Opcional: certificado Authenticode en WINDOWS_CERTIFICATE o Azure Trusted
#     Signing. Sin secretos los paquetes se generan sin firmar (ver sign-windows.ps1).
#   - Opcional: lrelease de Qt para recompilar las traducciones. Si no esta, se usa el
#     luciotech_es.qm ya compilado que vive en src\luciotech\ui\translations.
#
# Resultado en build\output:
#   LucioTechServiceManager-<version>-windows-x64.msi
#   LucioTechServiceManager-<version>-Windows-x64-portable.zip
#
# NOTA: la compilacion real la hace .github/workflows/build.yml en cada etiqueta v*.
# En el equipo de desarrollo no se han instalado Nuitka ni WiX (regla 1 de AGENTS.md).

param(
    [ValidateSet("x64", "arm64")]
    [string]$Arch = "x64",
    [switch]$SkipSmokeTest,
    [string]$PythonExe = ""
)

$ErrorActionPreference = "Stop"
Set-Item Env:PYTHONIOENCODING UTF-8

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$appId = "luciotech-service-manager"
$distName = "LucioTechServiceManager"
$buildDir = Join-Path $root "build"
$distDir = Join-Path $buildDir "dist"
$tmpDir = Join-Path $buildDir "tmp\nuitka"
$nuitkaOutputDir = Join-Path $tmpDir "output"
$outputDir = Join-Path $buildDir "output"
$appDistDir = Join-Path $distDir $distName

$version = (Get-Content (Join-Path $root "VERSION") -Raw).Trim()
if (-not $version) {
    throw "No se pudo leer la version de VERSION."
}
# Windows exige cuatro numeros en la version del archivo.
$windowsVersion = "$version.0"
$archTag = if ($Arch -eq "arm64") { "arm64" } else { "x64" }
Write-Output "Arquitectura: $Arch"

# Interprete: el .venv del proyecto, o cualquiera de los .venvNNN que se usan para probar
# las versiones soportadas. En la CI no hay ninguno y se usa el python del sistema.
$python = $PythonExe
if (-not $python) {
    $candidates = @(".venv", ".venv311", ".venv312", ".venv313", ".venv314", ".venv310") |
        ForEach-Object { Join-Path $root "$_\Scripts\python.exe" }
    $python = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $python) {
    $python = "python"
}
Write-Output "Interprete: $python"

New-Item -ItemType Directory -Force -Path $distDir, $tmpDir, $outputDir, $nuitkaOutputDir | Out-Null
Remove-Item "$distDir\*" -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item "$nuitkaOutputDir\*" -Recurse -Force -ErrorAction SilentlyContinue

# 1. Traducciones: si hay lrelease se recompila el .qm; si no, se usa el que ya esta.
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "compile-translations.ps1")

# 2. Nuitka. Se usa --standalone (carpeta con el ejecutable y sus dependencias) en lugar de
#    --onefile: arranca mas rapido y los antivirus lo marcan menos que un unico .exe que se
#    descomprime en cada ejecucion.
Write-Output "Compilando con Nuitka $version ..."

# Compilador de C. Se prefiere MSVC (es el que hay en la CI); si la maquina no tiene las
# Build Tools con la carga de trabajo de C++, se usa MinGW64, que Nuitka descarga solo.
$vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
if (-not (Test-Path $vswhere)) {
    # En Windows ARM64 puede no existir la carpeta (x86); vswhere vive en Program Files.
    $vswhere = Join-Path $env:ProgramFiles "Microsoft Visual Studio\Installer\vswhere.exe"
}
$vcComponent = if ($Arch -eq "arm64") {
    "Microsoft.VisualStudio.Component.VC.Tools.ARM64"
}
else {
    "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"
}
$msvcPath = $null
if (Test-Path $vswhere) {
    $msvcPath = & $vswhere -latest -products '*' -requires $vcComponent -property installationPath 2>$null
}
if ($msvcPath) {
    Write-Output "  compilador: MSVC ($msvcPath)"
    $compilerArgs = @("--msvc=latest")
}
elseif ($Arch -eq "arm64") {
    # MinGW64 no puede generar binarios ARM64: sin las Build Tools ARM64 no hay build.
    throw "No hay Visual Studio Build Tools con C++ para ARM64. Instala la carga de trabajo ARM64."
}
else {
    Write-Output "  compilador: MinGW64 (no hay Visual Studio Build Tools con C++)"
    $compilerArgs = @("--mingw64")
}

# El paquete vive en src\, no en la raiz: sin esto Nuitka no encuentra `luciotech`.
$env:PYTHONPATH = Join-Path $root "src"

$nuitkaArgs = @(
    "--standalone"
    "--assume-yes-for-downloads"
    "--remove-output"
    $compilerArgs
    "--enable-plugin=pyqt6"
    "--windows-console-mode=disable"
    "--windows-icon-from-ico=$(Join-Path $root 'packaging\icons\luciotech-service-manager.ico')"
    "--company-name=Ing. Lucio"
    "--product-name=LucioTech Service Manager"
    "--file-description=Recepcion, diagnostico y reparacion de equipos"
    "--file-version=$windowsVersion"
    "--product-version=$windowsVersion"
    "--copyright=Copyright (c) 2026 Washington Indacochea Delgado"
    "--include-package=luciotech"
    "--include-data-dir=$(Join-Path $root 'src\luciotech\ui\resources')=luciotech\ui\resources"
    "--include-data-dir=$(Join-Path $root 'src\luciotech\ui\translations')=luciotech\ui\translations"
    "--include-data-dir=$(Join-Path $root 'src\luciotech\demo\photos')=luciotech\demo\photos"
    # Alembic lee los .py de las migraciones del disco, y --include-data-dir se salta los
    # .py porque los considera codigo: hay que usar la variante "raw", que copia todo. Sin
    # esto la aplicacion instalada arranca pero no puede crear ni actualizar la base.
    "--include-raw-dir=$(Join-Path $root 'src\luciotech\database\migrations')=luciotech\database\migrations"
    "--output-filename=$appId.exe"
    "--output-dir=$nuitkaOutputDir"
    (Join-Path $root "src\luciotech\main.py")
)

& $python -m nuitka @nuitkaArgs
if ($LASTEXITCODE -ne 0) {
    throw "Nuitka fallo con codigo $LASTEXITCODE."
}

$builtExe = Get-ChildItem -Path $nuitkaOutputDir -Recurse -Filter "$appId.exe" |
    Where-Object { $_.FullName -like "*.dist\$appId.exe" } |
    Select-Object -First 1
if (-not $builtExe) {
    throw "No se encontro $appId.exe en la salida de Nuitka."
}

# 3. Carpeta de distribucion: la misma para el instalador y para el ZIP portable.
Copy-Item $builtExe.Directory.FullName $appDistDir -Recurse -Force
Copy-Item (Join-Path $root "LICENSE") "$distDir\" -Force

# 4. Comprobacion de arranque del ejecutable recien compilado. Se usa Start-Process
#    porque el .exe se compila sin consola: con el operador & PowerShell no esperaria a
#    que terminara ni dejaria leer el codigo de salida.
if (-not $SkipSmokeTest) {
    Write-Output "Probando el arranque del ejecutable ..."
    $smokeProcess = Start-Process -FilePath (Join-Path $appDistDir "$appId.exe") `
        -ArgumentList "--smoke-test" -Wait -PassThru
    $reportPath = Join-Path $env:TEMP "luciotech-smoke-test.txt"
    if (Test-Path $reportPath) {
        Get-Content $reportPath | ForEach-Object { Write-Output "  $_" }
    }
    if ($smokeProcess.ExitCode -ne 0) {
        throw "El ejecutable compilado no paso la prueba de arranque (codigo $($smokeProcess.ExitCode))."
    }
}

# 5. Firma opcional del ejecutable. Se firma antes de meterlo en el ZIP para que la
#    version portable tambien lleve la firma cuando hay certificado configurado.
$builtAppExe = Join-Path $appDistDir "$appId.exe"
& (Join-Path $PSScriptRoot 'sign-windows.ps1') $builtAppExe

# 6. ZIP portable.
$portableZipPath = Join-Path $outputDir "$distName-$version-Windows-$archTag-portable.zip"
if (Test-Path $portableZipPath) {
    Remove-Item $portableZipPath -Force
}
Compress-Archive -Path "$distDir\$distName", "$distDir\LICENSE" -DestinationPath $portableZipPath
Write-Output "ZIP portable: $portableZipPath"

# 7. Instalador MSI con WiX v5. Un MSI es un paquete estructurado y se puede firmar;
#    el antiguo NSIS generaba un EXE autocontenedor con un overlay que dispara los
#    falsos positivos de los antivirus (Deteccion 1/68 de Trapmine en v0.1.0).
$installerName = "$distName-$version-windows-$archTag.msi"
$msiPath = Join-Path $outputDir $installerName
$wix = Get-Command wix -ErrorAction SilentlyContinue
if ($wix) {
    # Arte del asistente y RTF de la GPLv3. Se generan desde el icono y desde LICENSE
    # en cada compilacion: asi el instalador nunca muestra el arte generico de WiX
    # y la pagina de licencia no se queda desfasada del texto que se instala.
    $artDir = Join-Path $buildDir 'tmp\installer-art'
    & $python (Join-Path $PSScriptRoot 'make_installer_art.py') --out $artDir
    if ($LASTEXITCODE -ne 0) {
        throw "No se pudo generar el arte del instalador (codigo $LASTEXITCODE)."
    }

    $wixArgs = @(
        'build'
        (Join-Path $PSScriptRoot 'luciotech-service-manager.wxs')
        '-arch', $Arch,
        '-ext', 'WixToolset.UI.wixext',
        '-culture', 'en-US',
        '-d', "Version=$version",
        '-d', "DisplayVersion=$version",
        '-d', "BinDir=$appDistDir",
        '-d', "IconPath=$(Join-Path $root 'packaging\icons\luciotech-service-manager.ico')",
        '-d', "LicensePath=$(Join-Path $root 'LICENSE')",
        '-d', "LicenseRtf=$(Join-Path $artDir 'license-gpl3.rtf')",
        '-d', "BannerBmp=$(Join-Path $artDir 'installer-banner.bmp')",
        '-d', "DialogBmp=$(Join-Path $artDir 'installer-dialog.bmp')",
        '-o', $msiPath
    )
    & $wix.Source @wixArgs
    if ($LASTEXITCODE -ne 0) {
        throw "wix build fallo con codigo $LASTEXITCODE."
    }
    # WiX deja los simbolos al lado: no son parte de la release.
    Remove-Item -Force -ErrorAction SilentlyContinue ([IO.Path]::ChangeExtension($msiPath, '.wixpdb'))
    & (Join-Path $PSScriptRoot 'sign-windows.ps1') $msiPath
    Write-Output "Instalador: $msiPath"
}
else {
    Write-Warning "No se encontro wix. Se creo el ZIP portable, pero no el MSI."
}

Write-Output ""
Write-Output "Archivos publicables en ${outputDir}:"
Get-ChildItem $outputDir | ForEach-Object { Write-Output "  $($_.Name)" }
