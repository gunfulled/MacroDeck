"""System tray icon so closing the window keeps MacroDeck running.

Closing the window hides it instead of quitting, which is what a macro pad needs:
the deck keeps working while the app sits in the tray. Quitting is explicit, from
the tray menu or the window's Quit action.

If no tray is available (headless session, or a platform without one) the window
closes normally, so the app never becomes unreachable.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QWidget


class TrayController(QObject):
    """Owns the tray icon and its menu. Emits intent, never acts directly."""

    show_requested = Signal()
    quit_requested = Signal()

    def __init__(self, window: QWidget, icon: QIcon | None = None) -> None:
        super().__init__(window)
        self._window = window
        self._icon = QSystemTrayIcon(icon if icon is not None else QIcon(), self)
        self._icon.setToolTip("MacroDeck")

        menu = QMenu()
        self._show_action = QAction("Show MacroDeck", menu)
        self._show_action.triggered.connect(self.show_requested.emit)
        menu.addAction(self._show_action)

        menu.addSeparator()

        self._quit_action = QAction("Quit MacroDeck", menu)
        self._quit_action.triggered.connect(self.quit_requested.emit)
        menu.addAction(self._quit_action)

        # Keep a reference: Qt does not own the menu once set on the icon.
        self._menu = menu
        self._icon.setContextMenu(menu)
        self._icon.activated.connect(self._on_activated)

    @property
    def available(self) -> bool:
        return QSystemTrayIcon.isSystemTrayAvailable()

    def show(self) -> bool:
        """Show the icon. Returns False when no tray exists."""
        if not self.available:
            return False
        self._icon.show()
        return True

    def hide(self) -> None:
        self._icon.hide()

    def set_tooltip(self, text: str) -> None:
        self._icon.setToolTip(text)

    def notify(self, title: str, message: str) -> None:
        if self._icon.isVisible():
            self._icon.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 4000)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        # A left click or double click brings the window back; the context menu
        # handles everything else.
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_requested.emit()


__all__ = ["TrayController"]
