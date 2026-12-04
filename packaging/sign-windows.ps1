<#
.SYNOPSIS
  Firma con Authenticode el ejecutable, el MSI o ambos.

.DESCRIPTION
  Se prueba en este orden:
    1. WINDOWS_CERTIFICATE (PFX en base64) + WINDOWS_CERTIFICATE_PASSWORD
    2. Azure Trusted Signing con AZURE_TENANT_ID, AZURE_CLIENT_ID, AZURE_CLIENT_SECRET,
       AZURE_SIGNING_ENDPOINT, AZURE_SIGNING_ACCOUNT y AZURE_CERT_PROFILE

  Sin secretos avisa y termina con exito, para que las compilaciones de prueba sigan
  produciendo paquetes. Con -Required falla si no hay firma valida: es lo que exigira
  la release cuando el certificado este configurado.

  Certificado autofirmado NO sirve: los antivirus y SmartScreen solo confian en un
  certificado de codigo emitido por una CA publica (OV/EV) o en Azure Trusted Signing.

.EJEMPLO
  pwsh packaging/sign-windows.ps1 build/dist/LucioTechServiceManager/luciotech-service-manager.exe build/output/*.msi
#>
param(
  [Parameter(Position = 0, ValueFromRemainingArguments = $true)]
  [string[]] $Files,
  [switch] $Required
)

$ErrorActionPreference = 'Stop'

function Write-Warn([string] $Message) {
  if ($env:GITHUB_ACTIONS) { Write-Output "::warning::$Message" } else { Write-Warning $Message }
}

function Find-SignTool {
  if ($env:SIGNTOOL) { return $env:SIGNTOOL }
  $onPath = Get-Command signtool.exe -ErrorAction SilentlyContinue
  if ($onPath) { return $onPath.Source }
  $kits = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10\bin'
  $found = Get-ChildItem -Path $kits -Recurse -Filter signtool.exe -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -match '\\x64\\signtool\.exe$' } |
    Sort-Object FullName -Descending | Select-Object -First 1
  if (-not $found) { throw 'No se encontro signtool.exe (falta el Windows SDK).' }
  return $found.FullName
}

function Invoke-SignTool([string[]] $Arguments) {
  & $script:SignToolPath @Arguments
  if ($LASTEXITCODE -ne 0) { throw "signtool $($Arguments[0]) fallo con codigo $LASTEXITCODE" }
}

$azureVars = 'AZURE_TENANT_ID', 'AZURE_CLIENT_ID', 'AZURE_CLIENT_SECRET',
             'AZURE_SIGNING_ENDPOINT', 'AZURE_SIGNING_ACCOUNT', 'AZURE_CERT_PROFILE'
$haveCert = [bool] $env:WINDOWS_CERTIFICATE
$haveAzure = -not ($azureVars | Where-Object { -not [Environment]::GetEnvironmentVariable($_) })

if ($Required -and -not $haveCert -and -not $haveAzure) {
  throw 'Falta la firma: configura WINDOWS_CERTIFICATE o los secretos AZURE_*.'
}
if (-not $Files -or $Files.Count -eq 0) { throw 'Hay que pasar al menos un archivo a firmar.' }
$Files = $Files | ForEach-Object { (Resolve-Path $_).Path }

if (-not $haveCert -and -not $haveAzure) {
  Write-Warn "Sin secretos de firma; los archivos quedan sin firmar: $($Files -join ', ')"
  exit 0
}

$script:SignToolPath = Find-SignTool
$common = @('sign', '/v', '/fd', 'SHA256', '/td', 'SHA256',
            '/d', 'LucioTech Service Manager',
            '/du', 'https://github.com/wachin/LucioTech-Service-Manager')
$tmp = Join-Path ([IO.Path]::GetTempPath()) "luciotech-sign-$([IO.Path]::GetRandomFileName())"
New-Item -ItemType Directory -Path $tmp | Out-Null

try {
  if ($haveCert) {
    # Nunca se imprime el PFX ni la contrasena.
    Write-Output "Firmando con WINDOWS_CERTIFICATE: $($Files -join ', ')"
    $pfx = Join-Path $tmp 'cert.pfx'
    [IO.File]::WriteAllBytes($pfx, [Convert]::FromBase64String($env:WINDOWS_CERTIFICATE))
    $ts = if ($env:WINDOWS_TIMESTAMP_URL) { $env:WINDOWS_TIMESTAMP_URL } else { 'http://timestamp.digicert.com' }
    $signArgs = $common + @('/tr', $ts, '/f', $pfx)
    if ($env:WINDOWS_CERTIFICATE_PASSWORD) { $signArgs += @('/p', $env:WINDOWS_CERTIFICATE_PASSWORD) }
    Invoke-SignTool ($signArgs + $Files)
  }
  else {
    Write-Output "Firmando con Azure Trusted Signing: $($Files -join ', ')"
    $trustedSigningVersion = '1.0.95'
    $trustedSigningSha256 = '3bfcf1e0a3cb42af1692f0a8ed45c15de070c2de86f28a59b2795d904d8a920f'
    $pkg = Join-Path $tmp 'trusted-signing.zip'
    $uri = "https://api.nuget.org/v3-flatcontainer/microsoft.trusted.signing.client/$trustedSigningVersion/microsoft.trusted.signing.client.$trustedSigningVersion.nupkg"
    Invoke-WebRequest -Uri $uri -OutFile $pkg
    if ((Get-FileHash -Path $pkg -Algorithm SHA256).Hash.ToLowerInvariant() -ne $trustedSigningSha256) {
      throw 'El checksum de Microsoft.Trusted.Signing.Client no coincide.'
    }
    Expand-Archive -Path $pkg -DestinationPath (Join-Path $tmp 'client') -Force
    $dlib = Get-ChildItem -Path (Join-Path $tmp 'client') -Recurse -Filter Azure.CodeSigning.Dlib.dll |
      Where-Object { $_.FullName -match '\\x64\\' } | Select-Object -First 1
    if (-not $dlib) { throw 'No se encontro Azure.CodeSigning.Dlib.dll.' }
    $metadata = Join-Path $tmp 'metadata.json'
    @{
      Endpoint               = $env:AZURE_SIGNING_ENDPOINT
      CodeSigningAccountName = $env:AZURE_SIGNING_ACCOUNT
      CertificateProfileName = $env:AZURE_CERT_PROFILE
    } | ConvertTo-Json | Set-Content -Path $metadata -Encoding utf8
    # dlib lee AZURE_TENANT_ID, AZURE_CLIENT_ID y AZURE_CLIENT_SECRET del entorno.
    $ts = if ($env:WINDOWS_TIMESTAMP_URL) { $env:WINDOWS_TIMESTAMP_URL } else { 'http://timestamp.acs.microsoft.com' }
    Invoke-SignTool ($common + @('/tr', $ts, '/dlib', $dlib.FullName, '/dmdf', $metadata) + $Files)
  }

  Invoke-SignTool (@('verify', '/pa', '/v') + $Files)
  if ($Required) {
    foreach ($file in $Files) {
      $signature = Get-AuthenticodeSignature -LiteralPath $file
      if (-not $signature -or $signature.Status -cne 'Valid' -or -not $signature.SignerCertificate) {
        throw "La firma de $file no es valida."
      }
    }
  }
}
finally {
  Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}
