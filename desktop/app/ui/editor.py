"""Button editor panel."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..audio.volume import VolumeController
from ..colours import readable_text_colour
from ..config.model import (
    ACTION_CONTROLLER,
    ACTION_VOLUME,
    ICON_MAX,
    LABEL_MAX,
    VOLUME_MASTER,
    Button,
    sanitise_colour,
    sanitise_fill_colour,
    sanitise_icon,
    sanitise_label,
)
from .widgets import Card, Divider

ICON_CHOICES = [
    ("\U0001F50A", "Speaker"),
    ("\U0001F3A4", "Microphone"),
    ("\U0001F3A7", "Headphones"),
    ("\U0001F3B5", "Music"),
    ("\U0001F3AE", "Gamepad"),
    ("\u23F8", "Pause"),
    ("\u25B6", "Play"),
]


class EditorPanel(Card):
    applied = Signal(object)

    def __init__(
        self,
        volume: VolumeController | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setMinimumWidth(300)

        self._button: Button | None = None
        self._colour = "#315A86"
        self._fill_colour = ""
        self._text_colour = ""
        self._volume = volume

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(8)

        title = QLabel("BUTTON EDITOR")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        self.heading = QLabel("Select a button")
        self.heading.setStyleSheet("font-size: 16pt; font-weight: 600; color: #ffffff;")
        layout.addWidget(self.heading)

        layout.addSpacing(2)
        layout.addWidget(Divider())
        layout.addSpacing(2)

        label_caption = QLabel("Label")
        label_caption.setObjectName("FieldLabel")
        layout.addWidget(label_caption)

        self.label_input = QLineEdit()
        self.label_input.setMaxLength(LABEL_MAX)
        self.label_input.setPlaceholderText("Up to 12 characters")
        self.label_input.textChanged.connect(self._update_preview)
        layout.addWidget(self.label_input)

        icon_caption = QLabel("Icon")
        icon_caption.setObjectName("FieldLabel")
        layout.addWidget(icon_caption)

        icon_row = QHBoxLayout()
        icon_row.setSpacing(6)
        self.icon_input = QLineEdit()
        self.icon_input.setMaxLength(ICON_MAX)
        self.icon_input.setPlaceholderText("Emoji, optional")
        self.icon_input.textChanged.connect(self._update_preview)
        icon_row.addWidget(self.icon_input, 1)
        self.icon_clear = QPushButton("Clear")
        self.icon_clear.setObjectName("Ghost")
        self.icon_clear.clicked.connect(lambda: self.icon_input.setText(""))
        icon_row.addWidget(self.icon_clear)
        layout.addLayout(icon_row)

        picker = QGridLayout()
        picker.setSpacing(4)
        for index, (emoji, name) in enumerate(ICON_CHOICES):
            chip = QPushButton(emoji)
            chip.setToolTip(name)
            chip.setFixedSize(34, 30)
            chip.setStyleSheet("font-size: 15pt;")
            chip.clicked.connect(lambda _=False, e=emoji: self.icon_input.setText(e))
            picker.addWidget(chip, index // 7, index % 7)
        layout.addLayout(picker)

        action_caption = QLabel("Action")
        action_caption.setObjectName("FieldLabel")
        layout.addWidget(action_caption)

        self.action_box = QComboBox()
        self.action_box.addItem("Controller button", ACTION_CONTROLLER)
        self.action_box.addItem("Volume slider", ACTION_VOLUME)
        self.action_box.currentIndexChanged.connect(self._on_action_changed)
        layout.addWidget(self.action_box)

        self.target_caption = QLabel("Volume target")
        self.target_caption.setObjectName("FieldLabel")
        layout.addWidget(self.target_caption)

        self.target_box = QComboBox()
        layout.addWidget(self.target_box)

        colour_caption = QLabel("Background colour")
        colour_caption.setObjectName("FieldLabel")
        layout.addWidget(colour_caption)

        colour_row = QHBoxLayout()
        colour_row.setSpacing(8)
        self.swatch = QLabel()
        self.swatch.setFixedSize(30, 30)
        colour_row.addWidget(self.swatch)
        self.colour_button = QPushButton("Choose...")
        self.colour_button.clicked.connect(self._choose_colour)
        colour_row.addWidget(self.colour_button)
        self.colour_value = QLabel(self._colour)
        self.colour_value.setObjectName("Hint")
        colour_row.addWidget(self.colour_value)
        colour_row.addStretch(1)
        layout.addLayout(colour_row)

        fill_caption = QLabel("Slider fill colour")
        fill_caption.setObjectName("FieldLabel")
        layout.addWidget(fill_caption)

        fill_row = QHBoxLayout()
        fill_row.setSpacing(8)
        self.fill_swatch = QLabel()
        self.fill_swatch.setFixedSize(30, 30)
        fill_row.addWidget(self.fill_swatch)
        self.fill_button = QPushButton("Choose...")
        self.fill_button.clicked.connect(self._choose_fill)
        fill_row.addWidget(self.fill_button)
        self.fill_reset = QPushButton("Use button")
        self.fill_reset.setObjectName("Ghost")
        self.fill_reset.clicked.connect(self._reset_fill)
        fill_row.addWidget(self.fill_reset)
        fill_row.addStretch(1)
        layout.addLayout(fill_row)

        text_caption = QLabel("Text colour")
        text_caption.setObjectName("FieldLabel")
        layout.addWidget(text_caption)

        text_row = QHBoxLayout()
        text_row.setSpacing(8)
        self.text_swatch = QLabel()
        self.text_swatch.setFixedSize(30, 30)
        text_row.addWidget(self.text_swatch)
        self.text_button = QPushButton("Choose...")
        self.text_button.clicked.connect(self._choose_text)
        text_row.addWidget(self.text_button)
        self.text_reset = QPushButton("Auto")
        self.text_reset.setObjectName("Ghost")
        self.text_reset.clicked.connect(self._reset_text)
        text_row.addWidget(self.text_reset)
        text_row.addStretch(1)
        layout.addLayout(text_row)

        preview_caption = QLabel("Preview")
        preview_caption.setObjectName("FieldLabel")
        layout.addWidget(preview_caption)

        self.preview = QLabel("Button 1")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(56)
        layout.addWidget(self.preview)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.revert_button = QPushButton("Revert")
        self.revert_button.setObjectName("Ghost")
        self.revert_button.clicked.connect(self._revert)
        self.apply_button = QPushButton("Apply")
        self.apply_button.setObjectName("Primary")
        self.apply_button.clicked.connect(self._apply)
        buttons.addWidget(self.revert_button)
        buttons.addWidget(self.apply_button)
        layout.addLayout(buttons)
        layout.addStretch(1)

        self._populate_targets()
        self._set_enabled(False)

    def _populate_targets(self) -> None:
        self.target_box.clear()
        if self._volume is None or not self._volume.supported:
            self.target_box.addItem("Volume unavailable", VOLUME_MASTER)
            self.target_box.setEnabled(False)
            return

        for target in self._volume.targets():
            self.target_box.addItem(target.label, target.id)
        self.target_box.setEnabled(True)

    def _set_enabled(self, enabled: bool) -> None:
        for widget in (
            self.label_input,
            self.icon_input,
            self.icon_clear,
            self.action_box,
            self.colour_button,
            self.fill_button,
            self.fill_reset,
            self.text_button,
            self.text_reset,
            self.apply_button,
            self.revert_button,
        ):
            widget.setEnabled(enabled)
        if enabled:
            self.target_box.setEnabled(self.action_box.currentData() == ACTION_VOLUME)

    def load(self, button: Button) -> None:
        self._button = button
        self._colour = button.colour
        self._fill_colour = button.fill_colour
        self._text_colour = button.text_colour
        self.heading.setText(f"Button {button.id}")
        self.label_input.setText(button.label)
        self.icon_input.setText(button.icon)

        index = self.action_box.findData(button.action)
        self.action_box.setCurrentIndex(index if index >= 0 else 0)

        target_index = self.target_box.findData(button.volume_target)
        if target_index >= 0:
            self.target_box.setCurrentIndex(target_index)

        self.colour_value.setText(button.colour)
        self._set_enabled(True)
        self._on_action_changed()
        self._update_preview()

    def _on_action_changed(self) -> None:
        is_volume = self.action_box.currentData() == ACTION_VOLUME
        self.target_box.setEnabled(is_volume and self._volume is not None)
        self.fill_button.setEnabled(is_volume)
        self.fill_reset.setEnabled(is_volume)

    def _choose_colour(self) -> None:
        chosen = QColorDialog.getColor(QColor(self._colour), self, "Button colour")
        if chosen.isValid():
            self._colour = sanitise_colour(chosen.name())
            self.colour_value.setText(self._colour)
            self._update_preview()

    def _choose_fill(self) -> None:
        start = self._fill_colour or self._colour
        chosen = QColorDialog.getColor(QColor(start), self, "Slider fill colour")
        if chosen.isValid():
            self._fill_colour = sanitise_fill_colour(chosen.name())
            self._update_preview()

    def _reset_fill(self) -> None:
        self._fill_colour = ""
        self._update_preview()

    def _choose_text(self) -> None:
        start = self._text_colour or self._colour
        chosen = QColorDialog.getColor(QColor(start), self, "Text colour")
        if chosen.isValid():
            self._text_colour = sanitise_fill_colour(chosen.name())
            self._update_preview()

    def _reset_text(self) -> None:
        self._text_colour = ""
        self._update_preview()

    def _update_preview(self) -> None:
        colour = self._colour
        text = self._text_colour or readable_text_colour(colour)
        label = sanitise_label(self.label_input.text(), "Button")
        icon = sanitise_icon(self.icon_input.text())
        shown = f"{icon} {label}".strip() if icon else label

        self.preview.setText(shown)
        self.preview.setStyleSheet(
            f"background: {colour}; color: {text}; border-radius: 10px;"
            "font-size: 15pt; font-weight: 600;"
        )
        self.swatch.setStyleSheet(
            f"background: {colour}; border: 1px solid #2f3542; border-radius: 8px;"
        )
        fill = self._fill_colour or colour
        self.fill_swatch.setStyleSheet(
            f"background: {fill}; border: 1px solid #2f3542; border-radius: 8px;"
        )
        self.text_swatch.setStyleSheet(
            f"background: {text}; border: 1px solid #2f3542; border-radius: 8px;"
        )
        self.text_reset.setToolTip(
            f"Automatic text colour for this background: {text}"
        )

    def _apply(self) -> None:
        if self._button is None:
            return

        label = sanitise_label(self.label_input.text(), f"Button {self._button.id}")
        self.label_input.setText(label)

        button = Button(
            id=self._button.id,
            label=label,
            colour=self._colour,
            icon=sanitise_icon(self.icon_input.text()),
            action=self.action_box.currentData() or ACTION_CONTROLLER,
            volume_target=self.target_box.currentData() or VOLUME_MASTER,
            fill_colour=self._fill_colour,
            text_colour=self._text_colour,
        ).normalised()
        self.applied.emit(button)

    def _revert(self) -> None:
        if self._button is not None:
            self.load(self._button)


__all__ = ["EditorPanel", "ICON_CHOICES"]
