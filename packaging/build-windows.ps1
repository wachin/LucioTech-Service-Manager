# Construye los paquetes de Windows con Nuitka y NSIS (seccion 24 del ROADMAP).
#
# Uso, desde cualquier carpeta y con el entorno virtual del proyecto ya instalado:
#
#     powershell -NoProfile -ExecutionPolicy Bypass -File .\packaging\build-windows.ps1
#
# Requisitos de compilacion (solo en la maquina que empaqueta):
#   - Visual Studio Build Tools con MSVC (Nuitka lo usa para compilar a C).
#   - NSIS (makensis). Si no esta, se genera el ZIP portable y se avisa.
#   - Opcional: lrelease de Qt para recompilar las traducciones. Si no esta, se usa el
#     luciotech_es.qm ya compilado que vive en src\luciotech\ui\translations.
#
# Resultado en build\output:
#   LucioTechServiceManager-<version>-setup.exe
#   LucioTechServiceManager-<version>-Windows-x64-portable.zip
#
# NOTA: este script no se ha podido ejecutar en el equipo de desarrollo porque Nuitka y
# NSIS no estan instalados (regla 1 de AGENTS.md: los instala el usuario). La compilacion
# real la hace .github/workflows/build.yml en cada etiqueta v*.

param(
    [switch]$SkipSmokeTest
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

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}

New-Item -ItemType Directory -Force -Path $distDir, $tmpDir, $outputDir, $nuitkaOutputDir | Out-Null
Remove-Item "$distDir\*" -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item "$nuitkaOutputDir\*" -Recurse -Force -ErrorAction SilentlyContinue

# 1. Traducciones: si hay lrelease se recompila el .qm; si no, se usa el que ya esta.
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "compile-translations.ps1")

# 2. Nuitka. Se usa --standalone (carpeta con el ejecutable y sus dependencias) en lugar de
#    --onefile: arranca mas rapido y los antivirus lo marcan menos que un unico .exe que se
#    descomprime en cada ejecucion.
Write-Output "Compilando con Nuitka $version ..."
$nuitkaArgs = @(
    "--standalone"
    "--assume-yes-for-downloads"
    "--remove-output"
    "--msvc=latest"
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
    # Alembic lee los .py de las migraciones desde el disco, no del importador: si no se
    # copian como datos, la aplicacion compilada no puede crear la base de datos.
    "--include-data-dir=$(Join-Path $root 'src\luciotech\database\migrations')=luciotech\database\migrations"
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
Copy-Item (Join-Path $root "packaging\icons\luciotech-service-manager.ico") "$distDir\" -Force
Copy-Item (Join-Path $root "packaging\icons\nsis-welcome.bmp") "$distDir\" -Force
Copy-Item (Join-Path $root "packaging\icons\nsis-header.bmp") "$distDir\" -Force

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

# 5. ZIP portable.
$portableZipPath = Join-Path $outputDir "$distName-$version-Windows-x64-portable.zip"
if (Test-Path $portableZipPath) {
    Remove-Item $portableZipPath -Force
}
Compress-Archive -Path "$distDir\$distName", "$distDir\LICENSE" -DestinationPath $portableZipPath
Write-Output "ZIP portable: $portableZipPath"

# 6. Instalador NSIS con la version ya puesta.
$installerName = "$distName-$version-setup.exe"
$nsiContent = Get-Content (Join-Path $root "packaging\luciotech-service-manager.nsi") -Raw
$nsiContent = $nsiContent -replace '!define VERSION "[^"]*"', "!define VERSION `"$windowsVersion`""
$nsiContent = $nsiContent -replace '!define INSTALLER_NAME "[^"]*"', "!define INSTALLER_NAME `"$installerName`""
$nsiContent = $nsiContent -replace '"DisplayVersion" "[^"]*"', "`"DisplayVersion`" `"$version`""
Set-Content -Path "$distDir\$appId.nsi" -Value $nsiContent -Encoding UTF8

$makensis = "C:\Program Files (x86)\NSIS\makensis.exe"
if (-not (Test-Path $makensis)) {
    $command = Get-Command makensis -ErrorAction SilentlyContinue
    if ($command) {
        $makensis = $command.Source
    }
}

if ($makensis -and (Test-Path $makensis)) {
    Push-Location $distDir
    try {
        & $makensis "$distDir\$appId.nsi"
        if ($LASTEXITCODE -ne 0) {
            throw "makensis fallo con codigo $LASTEXITCODE."
        }
        Move-Item (Join-Path $distDir $installerName) $outputDir -Force
        Write-Output "Instalador: $(Join-Path $outputDir $installerName)"
    }
    finally {
        Pop-Location
    }
}
else {
    Write-Warning "No se encontro makensis. Se creo el ZIP portable, pero no el instalador."
}

Write-Output ""
Write-Output "Archivos publicables en ${outputDir}:"
Get-ChildItem $outputDir | ForEach-Object { Write-Output "  $($_.Name)" }
