# Build MacroDeck for Windows.
#
#   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
#
# Produces dist\MacroDeck\MacroDeck.exe. The virtual gamepad additionally needs
# HIDMaestro installed on the target machine and pythonnet available to the
# bundled interpreter; see docs/README.md.

$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

$python = if ($env:PYTHON) { $env:PYTHON } else { "..\.venv\Scripts\python.exe" }

Write-Host "==> icon"
& $python tools\make_icon.py

Write-Host "==> pyinstaller"
& $python -m PyInstaller --noconfirm --clean packaging\MacroDeck.spec

$exe = "dist\MacroDeck\MacroDeck.exe"
if (-not (Test-Path $exe)) {
    throw "build failed: $exe not produced"
}

Write-Host "==> done: $exe"

# The installer is optional: it needs Inno Setup 6, which is not a Python
# dependency. Skip it with -NoInstaller when only the exe folder is wanted.
$iscc = Get-Command iscc.exe -ErrorAction SilentlyContinue
if (-not $iscc) {
    $candidates = @(
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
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
} else {
    Write-Host "==> installer skipped: Inno Setup 6 not found"
    Write-Host "    install it from https://jrsoftware.org/isdl.php, then run:"
    Write-Host "    iscc packaging\installer.iss"
}
