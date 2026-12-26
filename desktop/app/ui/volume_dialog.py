"""Volume slider popup shown when a volume button is tapped."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..audio.volume import VolumeController, per_app_supported
from ..colours import readable_text_colour
from ..config.model import Button


class VolumeSlider(QWidget):
    """Horizontal slider that paints its own fill and a centred percentage."""

    valueChanged = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(64)
        self.setMinimumWidth(320)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._value = 50
        self._fill = "#315A86"
        self._dragging = False

    def value(self) -> int:
        return self._value

    def set_value(self, value: int, notify: bool = False) -> None:
        value = max(0, min(100, int(value)))
        if value == self._value:
            return
        self._value = value
        self.update()
        if notify:
            self.valueChanged.emit(value)

    def set_fill_colour(self, colour: str) -> None:
        self._fill = colour
        self.update()

    def _value_at(self, x: float) -> int:
        margin = 12.0
        span = max(1.0, self.width() - margin * 2)
        ratio = (x - margin) / span
        return max(0, min(100, int(round(ratio * 100))))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self.set_value(self._value_at(event.position().x()), notify=True)

    def mouseMoveEvent(self, event) -> None:
        if self._dragging:
            self.set_value(self._value_at(event.position().x()), notify=True)

    def mouseReleaseEvent(self, event) -> None:
        self._dragging = False

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        margin = 12.0
        height = 30.0
        top = (self.height() - height) / 2
        width = max(1.0, self.width() - margin * 2)
        radius = height / 2

        track = QPainterPath()
        track.addRoundedRect(QRectF(margin, top, width, height), radius, radius)
        painter.fillPath(track, QColor("#1b2029"))

        filled = width * (self._value / 100.0)
        if filled > 0:
            fill = QPainterPath()
            fill.addRoundedRect(
                QRectF(margin, top, max(filled, radius * 2), height), radius, radius
            )
            painter.fillPath(fill, QColor(self._fill))

        painter.setPen(
            QColor(
                readable_text_colour(self._fill)
                if filled > width * 0.5
                else "#e6eaf2"
            )
        )
        font = painter.font()
        font.setPointSize(13)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(
            QRectF(margin, top, width, height),
            Qt.AlignmentFlag.AlignCenter,
            f"{self._value}%",
        )
        painter.end()


class VolumeDialog(QDialog):
    """Target picker plus slider, applying changes live."""

    def __init__(
        self,
        button: Button,
        controller: VolumeController,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Volume — {button.label}")
        self.setMinimumWidth(420)
        self.setModal(True)

        self._button = button
        self._controller = controller
        self._targets = controller.targets()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(14)

        heading = QHBoxLayout()
        heading.setSpacing(8)
        icon = QLabel(button.icon or "\U0001F50A")
        icon.setStyleSheet("font-size: 22pt;")
        heading.addWidget(icon)
        title = QLabel(button.label)
        title.setStyleSheet("font-size: 17pt; font-weight: 600; color: #ffffff;")
        heading.addWidget(title)
        heading.addStretch(1)
        layout.addLayout(heading)

        self.target_box = QComboBox()
        for target in self._targets:
            self.target_box.addItem(target.label, target.id)
        if not self._targets:
            self.target_box.addItem("No volume devices found", "")
            self.target_box.setEnabled(False)
        layout.addWidget(self.target_box)

        self.slider = VolumeSlider()
        self.slider.set_fill_colour(button.slider_colour)
        layout.addWidget(self.slider)

        self.note = QLabel()
        self.note.setObjectName("Hint")
        self.note.setWordWrap(True)
        self._base_note = ""
        if not per_app_supported():
            self._base_note = (
                "Per-app volume is not available on macOS without a virtual audio "
                "driver, so this controls master, output and input devices."
            )
            self.note.setText(self._base_note)
        layout.addWidget(self.note)

        footer = QHBoxLayout()
        footer.addStretch(1)
        close_button = QPushButton("Done")
        close_button.setObjectName("Primary")
        close_button.clicked.connect(self.accept)
        footer.addWidget(close_button)
        layout.addLayout(footer)

        self.target_box.currentIndexChanged.connect(self._load_target)
        self.slider.valueChanged.connect(self._apply)

        self._select_initial_target()
        self._load_target()

    def _select_initial_target(self) -> None:
        wanted = self._button.volume_target
        for index in range(self.target_box.count()):
            if self.target_box.itemData(index) == wanted:
                self.target_box.setCurrentIndex(index)
                return

    def _current_target(self) -> str:
        return self.target_box.currentData() or ""

    def _load_target(self) -> None:
        target = self._current_target()
        if not target:
            self.slider.setEnabled(False)
            self.note.setText(self._base_note)
            return

        self.slider.setEnabled(True)
        level = self._controller.get(target)
        if level is None:
            self.slider.set_value(0)
            self.note.setText(f"{target} does not report a volume level.")
            return
        # Clear a warning left by a previously selected target.
        self.note.setText(self._base_note)
        self.slider.set_value(level)

    def _apply(self, value: int) -> None:
        target = self._current_target()
        if target:
            self._controller.set(target, value)


__all__ = ["VolumeDialog", "VolumeSlider"]
