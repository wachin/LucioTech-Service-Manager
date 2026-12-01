# Compila las traducciones de Qt antes de empaquetar (seccion 21 y 24).
#
# Uso:
#
#     powershell -NoProfile -ExecutionPolicy Bypass -File .\packaging\compile-translations.ps1
#
# Lee translations\*.ts y escribe el .qm correspondiente en src\luciotech\ui\translations,
# que es la carpeta que la aplicacion carga al arrancar y la que Nuitka copia al paquete.
#
# Si no se encuentra lrelease no se falla: se avisa y se deja el .qm que ya esta en el
# repositorio, para poder compilar en una maquina sin Qt instalado.

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$translationsDir = Join-Path $root "translations"
$targetDir = Join-Path $root "src\luciotech\ui\translations"

function Get-LRelease {
    $command = Get-Command lrelease -ErrorAction SilentlyContinue
    if ($command) {
        return $command.Source
    }

    $pyqtLrelease = & python -c "import pathlib, PyQt6; print(pathlib.Path(PyQt6.__file__).parent / 'Qt6' / 'bin' / 'lrelease.exe')" 2>$null
    if ($LASTEXITCODE -eq 0 -and $pyqtLrelease -and (Test-Path $pyqtLrelease)) {
        return "$pyqtLrelease"
    }

    $searchRoots = @()
    if ($env:QTDIR) {
        $searchRoots += $env:QTDIR
    }
    $searchRoots += "C:\Qt"
    if ($env:USERPROFILE) {
        $searchRoots += (Join-Path $env:USERPROFILE "Qt")
    }

    foreach ($candidate in ($searchRoots | Select-Object -Unique)) {
        if (-not (Test-Path $candidate)) {
            continue
        }
        $found = Get-ChildItem -Path $candidate -Recurse -Filter lrelease.exe -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending
        if ($found) {
            return $found[0].FullName
        }
    }

    return $null
}

if (-not (Test-Path $translationsDir)) {
    Write-Warning "No existe $translationsDir; se usan las traducciones ya compiladas."
    exit 0
}

$lrelease = Get-LRelease
if (-not $lrelease) {
    Write-Warning "No se encontro lrelease.exe. Se usan los .qm que ya estan en $targetDir."
    exit 0
}

New-Item -ItemType Directory -Force -Path $targetDir | Out-Null
Write-Output "Compilando traducciones con: $lrelease"

Get-ChildItem -Path $translationsDir -Filter *.ts | ForEach-Object {
    $qmPath = Join-Path $targetDir ([System.IO.Path]::GetFileNameWithoutExtension($_.Name) + ".qm")
    & $lrelease $_.FullName -qm $qmPath
    if ($LASTEXITCODE -ne 0) {
        throw "lrelease fallo con $($_.Name) (codigo $LASTEXITCODE)."
    }
    Write-Output "  $($_.Name) -> $qmPath"
}
