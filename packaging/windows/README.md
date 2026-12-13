# Offline Windows installer

Build this on a 64-bit Windows machine. The produced `Setup.exe` contains the
Python application, Python packages, the standalone Next.js server, and a
portable Node runtime; the installation computer never downloads anything.

## One-time build-machine setup

Install Python 3.11 x64, Node.js 20 x64, and Inno Setup 6. Download the **ZIP**
distribution of the same Node major version (for example
`node-v20.x.x-win-x64.zip`) onto the build machine. Do not use the MSI: the ZIP
is what gets bundled in the installer.

From the repository root, run PowerShell:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\packaging\windows\build.ps1 `
  -NodeZip C:\installers\node-v20.x.x-win-x64.zip `
  -LicensePublicKey C:\keys\license_public.pem
```

The final artifact is `packaging\windows\output\BoardgameCafeManager-Setup-1.4.1.exe`.

## What the build does

- Runs `npm ci` and builds Next with `output: 'standalone'`.
- Packages `backend/run_backend.py` as a `--onedir` bundle (`backend.exe` plus
  its `_internal` folder) with the Uvicorn imports and dynamic
  password/QR/spreadsheet libraries that PyInstaller cannot discover on its own.
  `--onedir` starts faster than `--onefile` because nothing is unpacked to a
  temp directory at launch.
- Extracts and bundles `node.exe` from the supplied Node ZIP.
- Bundles the supplied public Ed25519 verification key as
  `assets\license_public.pem`; the launcher passes that path to the backend.
- Compiles `installer.iss`, which uses the branded multi-resolution icon and
  offers Start Menu and optional Desktop shortcuts.

The installed database and logs live in `%LOCALAPPDATA%\BoardgameCafe`, not
under Program Files, so normal users can run the application without elevated
permissions. On a first start, the packaged backend safely creates the base
data, including `admin` / `admin123`; it never resets an existing database.
Startup logs are written as UTF-8 so Persian messages work on Windows systems
configured with legacy code pages.

The packaged backend automatically looks for the public key in both
`{install folder}\assets\license_public.pem` and
`%LOCALAPPDATA%\BoardgameCafe\license_public.pem`. This makes the bundled key
work without a machine-level environment variable and provides a simple
per-user fallback for an existing installation.

## Public-key safety

Provide the **public** PEM file with `-LicensePublicKey`. It is safe and
necessary to distribute that verification key. Never include the private key
used to issue licenses in the installer, application folder, or a customer
computer.

To regenerate the included icon after changing its source, run:

```powershell
python .\packaging\windows\assets\generate_icon.py
```
