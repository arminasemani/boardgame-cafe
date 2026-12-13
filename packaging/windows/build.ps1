[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)]
  [ValidateScript({ Test-Path $_ -PathType Leaf })]
  [string]$NodeZip,
  [Parameter(Mandatory = $true)]
  [ValidateScript({ Test-Path $_ -PathType Leaf })]
  [string]$LicensePublicKey,
  [string]$Python = "python",
  [switch]$SkipInstaller
)

$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Stage = Join-Path $PSScriptRoot 'staging'
$Frontend = Join-Path $Root 'frontend'
$Backend = Join-Path $Root 'backend'

function Copy-Tree([string]$Source, [string]$Destination) {
  New-Item -ItemType Directory -Force -Path $Destination | Out-Null
  Copy-Item -Path (Join-Path $Source '*') -Destination $Destination -Recurse -Force
}

Push-Location $Backend
try {
  # Build on 64-bit Windows with the same Python major/minor you support.
  & $Python -m pip install --upgrade pip pyinstaller
  & $Python -m pip install -r requirements.txt
  # Ensure pywin32 DLLs (pywintypes / win32print) are registered & verifiable on Windows build host
  & $Python -c "import win32print; print('win32print OK:', win32print.GetDefaultPrinter() if hasattr(win32print, 'GetDefaultPrinter') else 'ready')"
  # --onedir starts substantially faster than --onefile: no per-launch unpack to
  # a temp directory and far less antivirus scanning (performance audit P1-4).
  & $Python -m PyInstaller --noconfirm --clean --onedir --name backend `
    --paths . --collect-submodules app --collect-submodules uvicorn `
    --add-data "app/assets;app/assets" `
    --collect-all passlib --collect-all bcrypt --collect-all qrcode `
    --collect-all openpyxl --collect-all PIL --collect-all pywin32 `
    --hidden-import win32print --hidden-import win32api --hidden-import pywintypes `
    --hidden-import uvicorn.logging --hidden-import uvicorn.loops `
    --hidden-import uvicorn.loops.auto --hidden-import uvicorn.protocols `
    --hidden-import uvicorn.protocols.http.h11_impl `
    --hidden-import uvicorn.protocols.websockets --hidden-import uvicorn.lifespan.on `
    run_backend.py
} finally { Pop-Location }

Push-Location $Frontend
try {
  npm ci
  # Clean prior .next output so new routes (/pos) and rewrites are always freshly compiled.
  Remove-Item -Recurse -Force (Join-Path $Frontend '.next') -ErrorAction SilentlyContinue
  # Rewrites are compiled by Next, so point the production build at the local API.
  $env:BACKEND_INTERNAL_URL = 'http://127.0.0.1:8000'
  npm run build
} finally { Pop-Location }

Remove-Item -Recurse -Force $Stage -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path $Stage | Out-Null
# --onedir emits dist\backend\backend.exe plus its _internal runtime folder.
Copy-Tree (Join-Path $Backend 'dist\backend') $Stage
Copy-Tree (Join-Path $Frontend '.next\standalone') (Join-Path $Stage 'frontend')
Copy-Tree (Join-Path $Frontend '.next\static') (Join-Path $Stage 'frontend\.next\static')
if (Test-Path (Join-Path $Frontend 'public')) { Copy-Tree (Join-Path $Frontend 'public') (Join-Path $Stage 'frontend\public') }

$NodeExtract = Join-Path $env:TEMP ('boardgame-cafe-node-' + [guid]::NewGuid())
Expand-Archive -LiteralPath $NodeZip -DestinationPath $NodeExtract -Force
$NodeExe = Get-ChildItem -Path $NodeExtract -Filter node.exe -Recurse | Select-Object -First 1
if (-not $NodeExe) { throw "NodeZip does not contain node.exe: $NodeZip" }
Copy-Item $NodeExe.FullName (Join-Path $Stage 'frontend\node.exe')
Remove-Item -Recurse -Force $NodeExtract

Copy-Item (Join-Path $PSScriptRoot 'launcher\Start Boardgame Cafe.cmd') (Join-Path $Stage 'Start Boardgame Cafe.cmd')
Copy-Tree (Join-Path $PSScriptRoot 'assets') (Join-Path $Stage 'assets')
# Only the public Ed25519 verification key is included. Never package the
# private signing key or any file that can create licenses.
Copy-Item $LicensePublicKey (Join-Path $Stage 'assets\license_public.pem') -Force

if (-not $SkipInstaller) {
  $Iscc = Get-Command ISCC.exe -ErrorAction SilentlyContinue
  if (-not $Iscc) { throw 'Inno Setup 6+ is required. Install it, then run this script again.' }
  Push-Location $PSScriptRoot
  try { & $Iscc.Source 'installer.iss' } finally { Pop-Location }
}

Write-Host "Offline package ready: $(Join-Path $PSScriptRoot 'output')"
