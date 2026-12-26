"""Button widgets. Every update touches only the widget that changed."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGridLayout, QPushButton, QWidget

from ..colours import hover_border, readable_text_colour
from ..config.model import Button


class DeckButton(QPushButton):
    """Mirrors one MacroDeck button. Restyles only itself."""

    def __init__(self, button: Button, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(150, 76)
        self.setMaximumHeight(96)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._button = button
        self._active = False
        self._selected = False
        self.restyle_count = 0
        self._paint()

    @property
    def button_id(self) -> int:
        return self._button.id

    def set_button(self, button: Button) -> None:
        if (
            button.label == self._button.label
            and button.colour == self._button.colour
            and button.icon == self._button.icon
            and button.id == self._button.id
        ):
            return
        self._button = button
        self._paint()

    def set_active(self, active: bool) -> None:
        if self._active == active:
            return
        self._active = active
        self._paint()

    def set_selected(self, selected: bool) -> None:
        if self._selected == selected:
            return
        self._selected = selected
        self._paint()

    def _paint(self) -> None:
        self.restyle_count += 1
        colour = "#34d399" if self._active else self._button.colour
        border = "2px solid #4f7cff" if self._selected else "1px solid #2f3542"
        icon = self._button.icon
        label = self._button.label
        shown = f"{icon} {label}".strip() if icon else label
        text = (
            readable_text_colour(colour)
            if self._active
            else self._button.label_colour
        )
        hover = hover_border(colour)
        self.setText(f"{shown}\n\n#{self._button.id}")
        self.setStyleSheet(
            f"""
            QPushButton {{
                background: {colour};
                color: {text};
                border: {border};
                border-radius: 10px;
                font-size: 15pt;
                font-weight: 600;
                padding: 6px;
            }}
            QPushButton:hover {{
                border: 2px solid {hover};
            }}
            """
        )


class PageGrid(QWidget):
    """The six buttons of one page, two columns by three rows."""

    selected = Signal(int)
    activated = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QGridLayout(self)
        self._layout.setSpacing(10)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._buttons: list[DeckButton] = []

        for index in range(6):
            widget = DeckButton(Button(index + 1, f"Button {index + 1}"))
            widget.clicked.connect(lambda _=False, i=index: self._on_click(i))
            self._layout.addWidget(widget, index // 2, index % 2)
            self._buttons.append(widget)

    def _on_click(self, index: int) -> None:
        self.selected.emit(self._buttons[index].button_id)
        self.activated.emit(self._buttons[index].button_id)

    def _find(self, button_id: int) -> DeckButton | None:
        for widget in self._buttons:
            if widget.button_id == button_id:
                return widget
        return None

    def show_page(self, buttons: list[Button]) -> None:
        for widget, button in zip(self._buttons, buttons):
            widget.set_button(button)

    def update_button(self, button: Button) -> None:
        """Refresh a single button, leaving the other five untouched."""
        widget = self._find(button.id)
        if widget is not None:
            widget.set_button(button)

    def set_selected(self, button_id: int) -> None:
        for widget in self._buttons:
            widget.set_selected(widget.button_id == button_id)

    def set_active(self, button_id: int, active: bool) -> None:
        widget = self._find(button_id)
        if widget is not None:
            widget.set_active(active)

    def clear_active(self) -> None:
        for widget in self._buttons:
            widget.set_active(False)


class TesterGrid(QWidget):
    """All 24 controller buttons with live state."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QGridLayout(self)
        layout.setSpacing(8)
        layout.setContentsMargins(0, 0, 0, 0)

        self._buttons: dict[int, QPushButton] = {}
        self._pressed: set[int] = set()

        for index in range(24):
            button_id = index + 1
            widget = QPushButton(str(button_id))
            widget.setMinimumSize(84, 50)
            widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            widget.setEnabled(False)
            layout.addWidget(widget, index // 6, index % 6)
            self._buttons[button_id] = widget
            self._paint(button_id)

    def _paint(self, button_id: int) -> None:
        widget = self._buttons[button_id]
        if button_id in self._pressed:
            accent = "#34d399"
            widget.setStyleSheet(
                f"background: {accent}; color: {readable_text_colour(accent)};"
                f"border: 1px solid {accent};"
                "border-radius: 8px; font-size: 15pt; font-weight: 700;"
            )
        else:
            widget.setStyleSheet(
                "background: #0f1115; color: #4d5563; border: 1px solid #232833;"
                "border-radius: 8px; font-size: 15pt; font-weight: 600;"
            )

    def set_pressed(self, button_id: int, pressed: bool) -> None:
        if button_id not in self._buttons:
            return
        if pressed:
            if button_id in self._pressed:
                return
            self._pressed.add(button_id)
        else:
            if button_id not in self._pressed:
                return
            self._pressed.discard(button_id)
        self._paint(button_id)

    def clear(self) -> None:
        for button_id in list(self._pressed):
            self._pressed.discard(button_id)
            self._paint(button_id)
