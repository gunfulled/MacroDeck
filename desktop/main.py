"""MacroDeck desktop application entry point."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from app.config.model import default_config_path
from app.ui.main_window import MainWindow
from app.ui.theme import STYLESHEET


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("MacroDeck")
    app.setApplicationDisplayName("MacroDeck")

    font = QFont()
    font.setFamilies(["SF Pro Text", "Segoe UI", "Inter", "Helvetica Neue", "Arial"])
    font.setPointSize(13)
    app.setFont(font)

    app.setStyleSheet(STYLESHEET)

    window = MainWindow(default_config_path())
    window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
