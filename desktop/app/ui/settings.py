"""Settings screen."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..communication.serial_link import list_ports
from .widgets import Card

BACKEND_HINT = {
    "win32": (
        "Windows needs HIDMaestro installed, pythonnet, and HIDMaestro.Core.dll "
        "on the path or in MACRODECK_HIDMAESTRO_DLL. Without them the deck still "
        "enumerates as a HID gamepad; only the on-screen test grid is unavailable."
    ),
    "darwin": "macOS uses the built-in IOHIDUserDevice backend; nothing to install.",
}
DEFAULT_BACKEND_HINT = "No virtual controller backend exists for this platform."


class SettingsPage(QWidget):
    connect_requested = Signal(str)
    disconnect_requested = Signal()
    refresh_requested = Signal()
    auto_connect_changed = Signal(bool)
    baud_changed = Signal(int)
    export_requested = Signal()
    import_requested = Signal()

    def __init__(self, config_path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._config_path = config_path

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 14, 0, 0)
        layout.setSpacing(12)

        serial_card = Card()
        serial_layout = QVBoxLayout(serial_card)
        serial_layout.setContentsMargins(18, 18, 18, 18)
        serial_layout.setSpacing(10)

        title = QLabel("SERIAL CONNECTION")
        title.setObjectName("SectionTitle")
        serial_layout.addWidget(title)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.port_select = QComboBox()
        self.port_select.setMinimumWidth(340)
        row.addWidget(self.port_select)

        refresh = QPushButton("Refresh")
        refresh.setObjectName("Ghost")
        refresh.clicked.connect(self.refresh_requested.emit)
        row.addWidget(refresh)

        self.connect_button = QPushButton("Connect")
        self.connect_button.setObjectName("Primary")
        self.connect_button.clicked.connect(self._toggle)
        row.addWidget(self.connect_button)
        row.addStretch(1)
        serial_layout.addLayout(row)

        baud_row = QHBoxLayout()
        baud_row.setSpacing(8)
        baud_caption = QLabel("Baud rate")
        baud_caption.setObjectName("FieldLabel")
        baud_row.addWidget(baud_caption)
        self.baud = QSpinBox()
        self.baud.setRange(9600, 1000000)
        self.baud.setSingleStep(9600)
        self.baud.setValue(115200)
        self.baud.valueChanged.connect(self.baud_changed.emit)
        baud_row.addWidget(self.baud)
        baud_row.addStretch(1)
        serial_layout.addLayout(baud_row)

        self.auto_connect = QCheckBox("Detect and connect automatically")
        self.auto_connect.setChecked(True)
        self.auto_connect.toggled.connect(self.auto_connect_changed.emit)
        serial_layout.addWidget(self.auto_connect)

        layout.addWidget(serial_card)

        controller_card = Card()
        controller_layout = QVBoxLayout(controller_card)
        controller_layout.setContentsMargins(18, 18, 18, 18)
        controller_layout.setSpacing(10)

        controller_title = QLabel("CONTROLLER")
        controller_title.setObjectName("SectionTitle")
        controller_layout.addWidget(controller_title)

        self.backend_label = QLabel("unknown")
        self.backend_label.setObjectName("Hint")
        self.backend_label.setWordWrap(True)
        self.backend_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        controller_layout.addWidget(self.backend_label)

        hint = QLabel(BACKEND_HINT.get(sys.platform, DEFAULT_BACKEND_HINT))
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        controller_layout.addWidget(hint)

        layout.addWidget(controller_card)

        info_card = Card()
        info_layout = QVBoxLayout(info_card)
        info_layout.setContentsMargins(18, 18, 18, 18)
        info_layout.setSpacing(10)

        info_title = QLabel("APPLICATION")
        info_title.setObjectName("SectionTitle")
        info_layout.addWidget(info_title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(9)
        grid.addWidget(QLabel("Configuration file"), 0, 0)
        path_label = QLabel(str(config_path))
        path_label.setObjectName("Hint")
        path_label.setWordWrap(True)
        grid.addWidget(path_label, 0, 1)
        grid.setColumnStretch(1, 1)
        info_layout.addLayout(grid)

        backup_row = QHBoxLayout()
        backup_row.setSpacing(8)
        self.export_button = QPushButton("Export configuration")
        self.export_button.setObjectName("Ghost")
        self.export_button.clicked.connect(self.export_requested.emit)
        backup_row.addWidget(self.export_button)
        self.import_button = QPushButton("Import configuration")
        self.import_button.setObjectName("Ghost")
        self.import_button.clicked.connect(self.import_requested.emit)
        backup_row.addWidget(self.import_button)
        backup_row.addStretch(1)
        info_layout.addLayout(backup_row)

        layout.addWidget(info_card)
        layout.addStretch(1)

    def _toggle(self) -> None:
        if self.connect_button.text() == "Disconnect":
            self.disconnect_requested.emit()
        else:
            self.connect_requested.emit(self.port_select.currentData() or "")

    def set_connected(self, connected: bool) -> None:
        self.connect_button.setText("Disconnect" if connected else "Connect")
        self.connect_button.setObjectName("Danger" if connected else "Primary")
        self.connect_button.style().unpolish(self.connect_button)
        self.connect_button.style().polish(self.connect_button)
        self.port_select.setEnabled(not connected)

    def set_backend(self, text: str) -> None:
        self.backend_label.setText(text)

    def refresh_ports(self, selected: str | None = None) -> None:
        current = selected or self.port_select.currentData()
        self.port_select.clear()
        for port in list_ports():
            self.port_select.addItem(port.label(), port.device)
        index = self.port_select.findData(current)
        if index >= 0:
            self.port_select.setCurrentIndex(index)
