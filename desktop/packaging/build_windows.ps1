# Build MacroDeck for Windows.
#
#   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
#   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -Sign
#   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -Sign -Thumbprint <sha1>
#
# Produces dist\MacroDeck\MacroDeck.exe. The virtual gamepad additionally needs
# HIDMaestro installed on the target machine and pythonnet available to the
# bundled interpreter; see docs/README.md.
#
# -Sign signs the exe and the installer when a code-signing certificate is
# available. Without one it reports that and still produces an unsigned build,
# because a certificate cannot be generated here; see sign_windows.ps1.

param(
    [switch]$NoInstaller,
    [switch]$Sign,
    [string]$Thumbprint,
    [string]$Pfx,
    [string]$PfxPassword,
    [string]$Endpoint,
    [string]$AccountName,
    [string]$ProfileName
)

$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

$python = if ($env:PYTHON) {
    $env:PYTHON
} elseif (Test-Path "..\.venv\Scripts\python.exe") {
    "..\.venv\Scripts\python.exe"
} else {
    # Fall back to whatever interpreter is running this script, so a checkout
    # without a .venv still builds instead of failing on a missing path.
    (Get-Command python -ErrorAction SilentlyContinue).Source
}
if (-not $python -or -not (Test-Path $python)) {
    throw "no python found; set PYTHON=C:\path\to\python.exe"
}

function Invoke-Sign([string]$Target) {
    if (-not $Sign) { return }
    $signArgs = @("-Path", $Target)
    if ($Thumbprint) { $signArgs += @("-Thumbprint", $Thumbprint) }
    if ($Pfx) { $signArgs += @("-Pfx", $Pfx) }
    if ($PfxPassword) { $signArgs += @("-PfxPassword", $PfxPassword) }
    if ($Endpoint) { $signArgs += @("-Endpoint", $Endpoint) }
    if ($AccountName) { $signArgs += @("-AccountName", $AccountName) }
    if ($ProfileName) { $signArgs += @("-ProfileName", $ProfileName) }

    & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass `
        -File (Join-Path $PSScriptRoot "sign_windows.ps1") @signArgs
    if ($LASTEXITCODE -eq 3) {
        Write-Host "==> signing skipped: no certificate available"
    } elseif ($LASTEXITCODE -ne 0) {
        throw "signing failed for $Target"
    }
}

Write-Host "==> icon"
& $python tools\make_icon.py

Write-Host "==> pyinstaller"
& $python -m PyInstaller --noconfirm --clean packaging\MacroDeck.spec

$exe = "dist\MacroDeck\MacroDeck.exe"
if (-not (Test-Path $exe)) {
    throw "build failed: $exe not produced"
}

Write-Host "==> done: $exe"

Invoke-Sign $exe

# The installer is optional: it needs Inno Setup 6, which is not a Python
# dependency. Skip it with -NoInstaller when only the exe folder is wanted.
$iscc = Get-Command iscc.exe -ErrorAction SilentlyContinue
if (-not $iscc) {
    $candidates = @(
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
        # winget installs per-user here, which is the common case.
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    )
    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) { $iscc = $candidate; break }
    }
}

if ($iscc) {
    Write-Host "==> installer"
    $appVersion = (Get-Content "..\VERSION" -Raw).Trim()
    & $iscc "/DAppVersion=$appVersion" packaging\installer.iss
    $setup = "dist\installer\MacroDeck-Setup-$appVersion.exe"
    if (-not (Test-Path $setup)) {
        throw "installer failed: $setup not produced"
    }
    Write-Host "==> done: $setup"
    Invoke-Sign $setup
} else {
    Write-Host "==> installer skipped: Inno Setup 6 not found"
    Write-Host "    install it from https://jrsoftware.org/isdl.php, then run:"
    Write-Host "    iscc packaging\installer.iss"
}
