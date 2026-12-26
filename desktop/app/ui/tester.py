"""Controller test screen."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .button_grid import TesterGrid
from .widgets import Card, StatusPill


class TesterPage(QWidget):
    release_all_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 14, 0, 0)
        layout.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("CONTROLLER TEST")
        title.setObjectName("SectionTitle")
        header.addWidget(title)
        header.addStretch(1)

        self.release_button = QPushButton("Release all")
        self.release_button.setObjectName("Danger")
        self.release_button.clicked.connect(self.release_all_requested.emit)
        header.addWidget(self.release_button)
        layout.addLayout(header)

        self.status = StatusPill("Controller backend unavailable", "warn")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        self.detail = QLabel("")
        self.detail.setObjectName("Hint")
        self.detail.setWordWrap(True)
        self.detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.detail.hide()
        layout.addWidget(self.detail)

        card = Card()
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(14, 14, 14, 14)
        self.grid = TesterGrid()
        card_layout.addWidget(self.grid)
        layout.addWidget(card)

        hint = QLabel(
            "Press a touchscreen button. The matching controller button lights up "
            "while it is held. If nothing lights up, the serial link is down."
        )
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch(1)

    def set_status(self, text: str, ok: bool) -> None:
        self.status.set_state(
            "ok" if ok else "warn",
            text if ok else "Controller backend unavailable",
        )
        self.detail.setText("" if ok else text)
        self.detail.setVisible(not ok)

    def set_pressed(self, button_id: int, pressed: bool) -> None:
        self.grid.set_pressed(button_id, pressed)

    def clear(self) -> None:
        self.grid.clear()
