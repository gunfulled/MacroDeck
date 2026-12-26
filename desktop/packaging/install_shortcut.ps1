# Register MacroDeck in the Start menu so it can be launched by typing its name.
#
#   powershell -ExecutionPolicy Bypass -File packaging\install_shortcut.ps1
#   powershell -ExecutionPolicy Bypass -File packaging\install_shortcut.ps1 -Remove
#
# Creates %APPDATA%\Microsoft\Windows\Start Menu\Programs\MacroDeck.lnk. Windows
# Search indexes that folder, so typing "MacroDeck" finds it straight away. The
# shortcut is per-user, so no administrator rights are needed.
#
# A frozen build (dist\MacroDeck\MacroDeck.exe) is used when present, otherwise
# the app is launched through pythonw.exe so no console window appears.

param(
    [switch]$Remove,
    [string]$Python
)

$ErrorActionPreference = "Stop"

$desktop = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$programs = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
$link = Join-Path $programs "MacroDeck.lnk"

if ($Remove) {
    if (Test-Path $link) {
        Remove-Item $link -Force
        Write-Host "removed: $link"
    } else {
        Write-Host "nothing to remove"
    }
    exit 0
}

# A frozen build is self-contained, so prefer it over an interpreter.
$frozen = Join-Path $desktop "dist\MacroDeck\MacroDeck.exe"
if (Test-Path $frozen) {
    $target = $frozen
    $arguments = ""
    $workdir = Split-Path $frozen
} else {
    if (-not $Python) { $Python = $env:PYTHON }
    if (-not $Python) {
        $candidates = @(
            "C:\c\PyEmbed\pythonw.exe",
            "C:\PyEmbed\pythonw.exe",
            (Join-Path $desktop "..\.venv\Scripts\pythonw.exe")
        )
        foreach ($candidate in $candidates) {
            if (Test-Path $candidate) { $Python = $candidate; break }
        }
    }
    if (-not $Python -or -not (Test-Path $Python)) {
        throw "no interpreter found; pass -Python <path to pythonw.exe>"
    }

    # python.exe would flash a console window, so prefer its windowed sibling.
    $Python = (Resolve-Path $Python).Path
    if ($Python -like "*\python.exe") {
        $windowed = Join-Path (Split-Path $Python) "pythonw.exe"
        if (Test-Path $windowed) { $Python = $windowed }
    }

    $target = $Python
    $arguments = '"' + (Join-Path $desktop "main.py") + '"'
    $workdir = $desktop
}

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($link)
$shortcut.TargetPath = $target
$shortcut.Arguments = $arguments
$shortcut.WorkingDirectory = $workdir
$shortcut.Description = "24-button touchscreen macro pad"

$icon = Join-Path $PSScriptRoot "MacroDeck.ico"
if (Test-Path $icon) { $shortcut.IconLocation = "$icon,0" }

$shortcut.Save()

Write-Host "created: $link"
Write-Host "target:  $target $arguments"
