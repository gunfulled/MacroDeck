# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for MacroDeck. Build with: pyinstaller packaging/MacroDeck.spec"""

import sys
from pathlib import Path

DESKTOP = Path(SPECPATH).parent
ROOT = DESKTOP.parent
ICON = DESKTOP / "packaging" / "MacroDeck.icns"
ICON_WIN = DESKTOP / "packaging" / "MacroDeck.ico"


def _app_version() -> str:
    """Read VERSION at the repository root, the single source of truth."""
    for parent in Path(SPECPATH).resolve().parents:
        candidate = parent / "VERSION"
        if candidate.is_file():
            text = candidate.read_text(encoding="utf-8").strip()
            if text:
                return text
    return "0.0.0"


APP_VERSION = _app_version()

block_cipher = None

a = Analysis(
    [str(DESKTOP / "main.py")],
    pathex=[str(DESKTOP)],
    binaries=[],
    datas=[
        # Licence texts must travel with the binary.
        (str(ROOT / "LICENSE"), "."),
        (str(ROOT / "THIRD-PARTY-NOTICES.md"), "."),
        (str(ROOT / "LICENSES"), "LICENSES"),
    ],
    hiddenimports=[
        "app",
        "app.audio",
        "app.audio.volume",
        "app.communication",
        "app.communication.protocol",
        "app.communication.serial_link",
        "app.config",
        "app.config.model",
        "app.controller",
        "app.controller.base",
        "app.controller.manager",
        "app.controller.null_backend",
        # Imported lazily inside manager.py, so name them explicitly or the
        # frozen build fails at runtime with ImportError.
        "app.controller.macos",
        "app.controller.windows",
        "app.ui",
        "app.ui.button_grid",
        "app.ui.editor",
        "app.ui.main_window",
        "app.ui.settings",
        "app.ui.tester",
        "app.ui.theme",
        "app.ui.volume_dialog",
        "app.ui.widgets",
        "serial.tools.list_ports",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "numpy", "pandas", "matplotlib", "PySide6.QtWebEngineCore"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="MacroDeck",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ICON if sys.platform == "darwin" else ICON_WIN) if (ICON.exists() or ICON_WIN.exists()) else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="MacroDeck",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="MacroDeck.app",
        icon=str(ICON) if ICON.exists() else None,
        bundle_identifier="ai.abacus.macrodeck",
        info_plist={
            "CFBundleName": "MacroDeck",
            "CFBundleDisplayName": "MacroDeck",
            "CFBundleShortVersionString": APP_VERSION,
            "CFBundleVersion": "1",
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "12.0",
            "NSHumanReadableCopyright": "MacroDeck, GPL-3.0-only",
        },
    )
