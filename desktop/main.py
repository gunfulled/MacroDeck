"""MacroDeck desktop application entry point."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QGuiApplication, QIcon
from PySide6.QtWidgets import QApplication

from app.config.model import default_config_path
from app.ui.main_window import MainWindow
from app.ui.native import apply_native_chrome
from app.ui.theme import STYLESHEET, font_stack


def _resource(name: str) -> Path | None:
    """Find a bundled resource in development and inside a frozen build."""
    candidates = [
        Path(getattr(sys, "_MEIPASS", "")) / name,
        Path(__file__).resolve().parent / "packaging" / name,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _font_families() -> list[str]:
    stack = font_stack()
    return [part.strip().strip('"') for part in stack.split(",")]


def main() -> int:
    # Fractional scaling keeps 125% and 150% Windows layouts crisp instead of
    # rounding to 100% or 200%.
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    # The native Windows style ignores most of a Qt stylesheet (combo arrows,
    # checkbox indicators, tab bar), so the same sheet renders differently on
    # each platform. Fusion honours it, which keeps the two builds identical.
    app.setStyle("Fusion")
    app.setApplicationName("MacroDeck")
    app.setApplicationDisplayName("MacroDeck")
    app.setOrganizationName("MacroDeck")

    icon = _resource("MacroDeck.ico") or _resource("MacroDeck.png")
    if icon is not None:
        app.setWindowIcon(QIcon(str(icon)))

    font = QFont()
    font.setFamilies(_font_families())
    font.setPointSize(13)
    app.setFont(font)

    app.setStyleSheet(STYLESHEET)

    window = MainWindow(default_config_path())
    window.show()
    apply_native_chrome(window)

    # Closing the window hides it to the tray, so the last window closing must
    # not end the process. Without a tray the flag is left alone and closing
    # quits as usual.
    if window.attach_tray(app.windowIcon()):
        app.setQuitOnLastWindowClosed(False)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
