@echo off
REM Double-click this file to build MacroDeck for Windows.
REM
REM It finds Python, installs what is missing, builds the exe, and builds the
REM installer when Inno Setup 6 is present. No PowerShell knowledge needed.
REM
REM Produces: dist\MacroDeck\MacroDeck.exe
REM           dist\installer\MacroDeck-Setup-0.1.0.exe  (if Inno Setup found)

setlocal
cd /d "%~dp0"

echo ============================================
echo  MacroDeck - Windows build
echo ============================================
echo.

REM Prefer the project venv, then any python on PATH.
set "PY="
if exist "..\.venv\Scripts\python.exe" set "PY=..\.venv\Scripts\python.exe"
if not defined PY (
    where py >nul 2>nul && set "PY=py -3"
)
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo Python was not found.
    echo.
    echo Install Python 3.11 or newer from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH" during setup, then run this again.
    echo.
    pause
    exit /b 1
)

echo Using Python: %PY%
echo.

REM VERSION at the repository root is the single source of truth.
set "APPVER="
for /f "usebackq delims=" %%v in ("..\VERSION") do if not defined APPVER set "APPVER=%%v"
if not defined APPVER set "APPVER=0.1.0"
echo Version: %APPVER%
echo.

echo [1/3] Installing dependencies
%PY% -m pip install --upgrade pip --quiet
%PY% -m pip install --quiet -r requirements.txt pyinstaller
if errorlevel 1 (
    echo.
    echo Dependency install failed. Check your internet connection and retry.
    pause
    exit /b 1
)

echo [2/3] Building the application
%PY% -m PyInstaller --noconfirm --clean packaging\MacroDeck.spec
if errorlevel 1 (
    echo.
    echo Build failed. The messages above say why.
    pause
    exit /b 1
)

if not exist "dist\MacroDeck\MacroDeck.exe" (
    echo.
    echo Build finished but dist\MacroDeck\MacroDeck.exe is missing.
    pause
    exit /b 1
)
echo       dist\MacroDeck\MacroDeck.exe
echo.

echo [3/3] Building the installer
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC (
    where iscc >nul 2>nul && set "ISCC=iscc"
)

if defined ISCC (
    "%ISCC%" /DAppVersion=%APPVER% packaging\installer.iss
    if errorlevel 1 (
        echo.
        echo Installer build failed. The app itself built fine and is usable.
        pause
        exit /b 1
    )
    echo       dist\installer\MacroDeck-Setup-%APPVER%.exe
) else (
    echo       Skipped - Inno Setup 6 not found.
    echo       Install it from https://jrsoftware.org/isdl.php and run this again
    echo       to get a single-file installer. The app above already works.
)

echo.
echo ============================================
echo  Done
echo ============================================
echo.
echo You can run dist\MacroDeck\MacroDeck.exe now.
echo.
pause
endlocal
