"""Main window: dashboard, controller tester and settings."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..communication.protocol import (
    ButtonEvent,
    ErrorEvent,
    LcdIdEvent,
    PageEvent,
    ReadyEvent,
    VolumeEvent,
    encode_page,
    encode_pages,
    encode_set,
)
from ..communication.serial_link import SerialLink
from ..audio.volume import VolumeController

# The HID report descriptor declares exactly 24 buttons, so pages beyond the
# fourth have no gamepad input. Kept here so the label and any future guard
# share one number.
HID_PAGE_LIMIT = 4
from ..config.model import (
    MAX_PAGES,
    icon_code,
    load_config,
    save_config,
)
from ..controller.manager import ControllerManager
from .button_grid import PageGrid
from .editor import EditorPanel
from .settings import SettingsPage
from .tester import TesterPage
from .tray import TrayController
from .widgets import Card, StatusPill


class MainWindow(QMainWindow):
    def __init__(self, config_path: Path) -> None:
        super().__init__()
        self.setWindowTitle("MacroDeck")
        self.setMinimumSize(940, 660)
        self.resize(1040, 720)

        self.config_path = config_path
        self.config, warnings = load_config(config_path)
        self.page = 0

        self.link = SerialLink(self)
        self.controller = ControllerManager(on_status=self._on_controller_status)
        self.volume = VolumeController()
        self._volume_open = False
        self._quitting = False
        self._tray: TrayController | None = None

        self._build_ui()
        self._wire()

        for warning in warnings:
            self.statusBar().showMessage(warning, 8000)

        self._refresh_page()
        self.settings.refresh_ports()
        self._connect_controller()
        self.link.set_auto_connect(True)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)

        outer = QVBoxLayout(central)
        outer.setContentsMargins(20, 18, 20, 12)
        outer.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(8)

        titles = QVBoxLayout()
        titles.setSpacing(1)
        title = QLabel("MacroDeck")
        title.setObjectName("Title")
        subtitle = QLabel("24-button touchscreen macro pad")
        subtitle.setObjectName("Subtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles)
        header.addStretch(1)

        self.deck_pill = StatusPill("Deck offline", "bad")
        header.addWidget(self.deck_pill)
        self.pad_pill = StatusPill("Controller offline", "bad")
        header.addWidget(self.pad_pill)
        outer.addLayout(header)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        outer.addWidget(self.tabs, 1)

        self.tabs.addTab(self._build_dashboard(), "Dashboard")
        self.tester = TesterPage()
        self.tabs.addTab(self.tester, "Controller test")
        self.settings = SettingsPage(self.config_path)
        self.tabs.addTab(self.settings, "Settings")

        self.statusBar().showMessage("Ready")

    def _build_dashboard(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 14, 0, 0)
        layout.setSpacing(16)

        left = QVBoxLayout()
        left.setSpacing(12)

        nav = QHBoxLayout()
        nav.setSpacing(8)
        self.prev_button = QPushButton("‹  Previous")
        self.prev_button.setObjectName("Ghost")
        self.prev_button.clicked.connect(lambda: self.change_page(-1))
        self.next_button = QPushButton("Next  ›")
        self.next_button.setObjectName("Ghost")
        self.next_button.clicked.connect(lambda: self.change_page(1))

        self.add_page_button = QPushButton("+ Page")
        self.add_page_button.setObjectName("Ghost")
        self.add_page_button.setToolTip("Append a new page of six buttons")
        self.add_page_button.clicked.connect(self.add_page)

        self.remove_page_button = QPushButton("− Page")
        self.remove_page_button.setObjectName("Ghost")
        self.remove_page_button.setToolTip("Remove the current page")
        self.remove_page_button.clicked.connect(self.remove_page)

        self.page_label = QLabel()
        self.page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.page_label.setStyleSheet("font-weight: 600; color: #c9cfd9;")
        nav.addWidget(self.prev_button)
        nav.addWidget(self.page_label, 1)
        nav.addWidget(self.next_button)
        nav.addWidget(self.add_page_button)
        nav.addWidget(self.remove_page_button)
        left.addLayout(nav)

        card = Card()
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(14, 14, 14, 14)
        self.grid = PageGrid()
        card_layout.addWidget(self.grid)
        card_layout.addStretch(1)
        left.addWidget(card, 1)

        layout.addLayout(left, 3)

        self.editor = EditorPanel(self.volume)
        editor_scroll = QScrollArea()
        editor_scroll.setWidget(self.editor)
        editor_scroll.setWidgetResizable(True)
        editor_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        editor_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        editor_scroll.setMinimumWidth(320)
        editor_scroll.setViewportMargins(0, 0, 6, 0)

        panel = QWidget()
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.setSpacing(10)
        panel_layout.addWidget(editor_scroll, 1)

        # Apply/Revert live outside the scroll area so the primary action stays
        # reachable at any window height; the panel itself is taller than 720px.
        footer = QHBoxLayout()
        footer.setSpacing(8)
        footer.addStretch(1)
        footer.addWidget(self.editor.revert_button)
        footer.addWidget(self.editor.apply_button)
        panel_layout.addLayout(footer)

        layout.addWidget(panel, 2)
        return page

    def _wire(self) -> None:
        self.link.event.connect(self._on_event)
        self.link.connected.connect(self._on_connected)
        self.link.disconnected.connect(self._on_disconnected)
        self.link.log.connect(lambda message: self.statusBar().showMessage(message, 5000))

        self.grid.selected.connect(self._on_select)
        self.grid.activated.connect(self._on_activated)
        self.editor.applied.connect(self._on_applied)

        self.tester.release_all_requested.connect(self._release_all)

        self.settings.connect_requested.connect(self._manual_connect)
        self.settings.disconnect_requested.connect(self.link.disconnect)
        self.settings.refresh_requested.connect(lambda: self.settings.refresh_ports())
        self.settings.auto_connect_changed.connect(self.link.set_auto_connect)
        self.settings.baud_changed.connect(self.link.set_baud)
        self.settings.export_requested.connect(self.export_configuration)
        self.settings.import_requested.connect(self.import_configuration)

    def _connect_controller(self) -> None:
        if not self.controller.connect():
            self.statusBar().showMessage(
                "Controller backend unavailable — open Settings for details", 12000
            )
        self._on_controller_status(self.controller.status)

    def _on_controller_status(self, status: str) -> None:
        connected = self.controller.connected
        self.pad_pill.set_state(
            "ok" if connected else "bad",
            "Controller ready" if connected else "Controller offline",
        )
        self.tester.set_status(status, connected)
        self.settings.set_backend(status)

    def _manual_connect(self, device: str) -> None:
        if not device:
            self.statusBar().showMessage("No serial port selected", 5000)
            return
        self.link.connect_port(device)

    def _on_connected(self, port: str, ready: object) -> None:
        self.deck_pill.set_state(
            "ok", f"Deck on {Path(port).name}" if port else "Deck ready"
        )
        self.settings.set_connected(True)

        if isinstance(ready, ReadyEvent):
            self.statusBar().showMessage(
                f"Connected: firmware {ready.firmware}, {ready.buttons} buttons, "
                f"{ready.pages} pages",
                6000,
            )
        self.sync_configuration()

    def _on_disconnected(self, reason: str) -> None:
        self.deck_pill.set_state("bad", "Deck offline")
        self.settings.set_connected(False)
        self.grid.clear_active()
        self.tester.clear()
        self.controller.release_all()
        self.statusBar().showMessage(f"Disconnected: {reason}", 8000)

    def sync_configuration(self) -> None:
        if not self.link.is_connected:
            return
        self.link.send(encode_pages(self.config.pages))
        for button in self.config.buttons:
            self.link.send(
                encode_set(
                    button.id,
                    button.label,
                    button.colour,
                    button.icon,
                    icon_code(button.icon),
                    button.text_colour,
                    button.action,
                )
            )
        self.link.send(encode_page(self.page + 1))

    def _on_event(self, event: object) -> None:
        if isinstance(event, ButtonEvent):
            self.controller.handle_button(event.button_id, event.pressed)
            self.tester.set_pressed(event.button_id, event.pressed)
            if (event.button_id - 1) // 6 == self.page:
                self.grid.set_active(event.button_id, event.pressed)

        elif isinstance(event, VolumeEvent):
            button = self.config.button(event.button_id)
            self.volume.set(button.volume_target, event.percent)
            self.statusBar().showMessage(
                f"{button.label}: {event.percent}%", 2000
            )

        elif isinstance(event, PageEvent):
            self.page = event.page - 1
            self._refresh_page()

        elif isinstance(event, ErrorEvent):
            self.statusBar().showMessage(f"Arduino error {event.code}: {event.detail}", 8000)

        elif isinstance(event, LcdIdEvent):
            self.statusBar().showMessage(f"Display controller {event.controller_id}", 5000)

    def _on_select(self, button_id: int) -> None:
        self.grid.set_selected(button_id)
        self.editor.load(self.config.button(button_id))

    def _on_activated(self, button_id: int) -> None:
        # Volume is adjusted on the panel's own slider, never in a desktop
        # dialog. Selecting the button in the grid is all this needs to do.
        self.grid.set_selected(button_id)

    def _on_applied(self, button) -> None:
        saved = self.config.set_button(
            button.id,
            button.label,
            button.colour,
            button.icon,
            button.action,
            button.volume_target,
            button.fill_colour,
            button.text_colour,
        )
        save_config(self.config_path, self.config)

        self.grid.update_button(saved)
        self.grid.set_selected(saved.id)
        self.editor.load(saved)

        self.link.send(
            encode_set(
                saved.id,
                saved.label,
                saved.colour,
                saved.icon,
                icon_code(saved.icon),
                saved.text_colour,
                saved.action,
            )
        )
        self.statusBar().showMessage(f"Button {saved.id} saved", 4000)

    def _release_all(self) -> None:
        self.controller.release_all()
        self.tester.clear()
        self.grid.clear_active()
        self.statusBar().showMessage("All controller buttons released", 4000)

    def change_page(self, direction: int) -> None:
        self.page = (self.page + direction) % self.config.pages
        self._refresh_page()
        self.link.send(encode_page(self.page + 1))

    def add_page(self) -> None:
        try:
            pages = self.config.add_page()
        except ValueError as error:
            self.statusBar().showMessage(str(error), 5000)
            return

        self.page = pages - 1
        self._save_and_sync()
        self._refresh_page()
        self.statusBar().showMessage(f"Added page {pages}", 4000)

    def remove_page(self) -> None:
        removed = self.page

        if not self.config.remove_page(removed):
            self.statusBar().showMessage("At least one page is required", 5000)
            return

        if self.page >= self.config.pages:
            self.page = self.config.pages - 1

        self._save_and_sync()
        self._refresh_page()
        self.statusBar().showMessage(f"Removed page {removed + 1}", 4000)

    def _save_and_sync(self) -> None:
        save_config(self.config_path, self.config)
        self.sync_configuration()

    def export_configuration(self) -> None:
        target, _ = QFileDialog.getSaveFileName(
            self, "Export configuration", "macrodeck-config.json", "JSON (*.json)"
        )
        if not target:
            return
        try:
            save_config(Path(target), self.config)
        except OSError as error:
            QMessageBox.warning(self, "Export failed", str(error))
            return
        self.statusBar().showMessage(f"Exported to {target}", 6000)

    def import_configuration(self) -> None:
        source, _ = QFileDialog.getOpenFileName(
            self, "Import configuration", "", "JSON (*.json)"
        )
        if not source:
            return

        loaded, warnings = load_config(Path(source))
        self.config = loaded
        self.page = 0
        save_config(self.config_path, self.config)
        self._refresh_page()
        self.editor.load(self.config.button(self.config.page_buttons(0)[0].id))
        self.sync_configuration()

        message = f"Imported {source}"
        if warnings:
            message += f"  ·  {len(warnings)} warning(s)"
        self.statusBar().showMessage(message, 8000)

    def _refresh_page(self) -> None:
        # The HID report descriptor fixes the gamepad at 24 buttons, so only the
        # first four pages reach games. Say so rather than leaving it implicit.
        suffix = "" if self.page < HID_PAGE_LIMIT else "  ·  no gamepad input"
        self.page_label.setText(
            f"Page {self.page + 1} of {self.config.pages}{suffix}"
        )
        self.grid.show_page(self.config.page_buttons(self.page))
        self.prev_button.setEnabled(self.page > 0)
        self.next_button.setEnabled(self.page < self.config.pages - 1)
        self.remove_page_button.setEnabled(self.config.pages > 1)
        self.add_page_button.setEnabled(self.config.pages < MAX_PAGES)

    def attach_tray(self, icon=None) -> bool:
        """Enable close-to-tray. Returns False when no tray is available."""
        tray = TrayController(self, icon)
        if not tray.show():
            return False
        tray.show_requested.connect(self._restore_from_tray)
        tray.quit_requested.connect(self.quit_application)
        self._tray = tray
        return True

    def _restore_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event) -> None:
        # Closing hides to the tray so the deck keeps working; quitting is
        # explicit. Without a tray the window closes for real, so the app can
        # never become unreachable.
        if self._tray is not None and not self._quitting:
            event.ignore()
            self.hide()
            self._tray.notify(
                "MacroDeck is still running",
                "The deck stays active. Use the tray icon to reopen or quit.",
            )
            return

        self.controller.release_all()
        self.controller.disconnect()
        self.link.shutdown()
        self.volume.close()
        if self._tray is not None:
            self._tray.hide()
        event.accept()

    def quit_application(self) -> None:
        """Leave the tray and exit, releasing the gamepad and the serial port."""
        self._quitting = True
        self.close()
        QApplication.quit()
