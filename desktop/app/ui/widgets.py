"""Small shared widgets."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QWidget

_STATES = {
    "ok": ("#0f2a1e", "#34d399", "#1d5c40"),
    "warn": ("#2a2110", "#fbbf24", "#5c4a1d"),
    "bad": ("#2a1416", "#f87171", "#5c2529"),
    "idle": ("#1c212b", "#8a93a3", "#2f3542"),
}


class StatusPill(QLabel):
    """A compact state chip. Only its own text and colours change."""

    def __init__(self, text: str, state: str = "idle", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_state(state, text)

    def set_state(self, state: str, text: str | None = None) -> None:
        background, colour, border = _STATES.get(state, _STATES["idle"])
        if text is not None:
            self.setText(text)
        self.setStyleSheet(
            f"background: {background}; color: {colour}; border: 1px solid {border};"
            "border-radius: 9px; padding: 4px 11px; font-size: 12pt; font-weight: 600;"
        )


class Card(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")


class Divider(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Divider")
        self.setFixedHeight(1)
