"""Selects the platform backend and keeps button state consistent."""

from __future__ import annotations

import sys
from typing import Callable

from .base import GamepadUnavailable, VirtualGamepad
from .null_backend import NullGamepad


def create_backend() -> VirtualGamepad:
    if sys.platform == "darwin":
        from .macos import MacOSGamepad

        return MacOSGamepad()
    if sys.platform == "win32":
        from .windows import WindowsGamepad

        return WindowsGamepad()
    return NullGamepad("No virtual controller backend for this platform")


class ControllerManager:
    """Owns the backend and guarantees no button stays stuck."""

    def __init__(
        self,
        backend: VirtualGamepad | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        self.backend = backend if backend is not None else create_backend()
        self._on_status = on_status
        self._connected = False
        self.last_error: str | None = None

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def status(self) -> str:
        return self.backend.status

    def _notify(self) -> None:
        if self._on_status:
            self._on_status(self.status)

    def connect(self) -> bool:
        try:
            self.backend.connect()
        except GamepadUnavailable as error:
            self._connected = False
            self.last_error = str(error)
            self._notify()
            return False

        self._connected = True
        self.last_error = None
        self._notify()
        return True

    def disconnect(self) -> None:
        try:
            self.backend.release_all()
            self.backend.disconnect()
        except GamepadUnavailable:
            pass
        self._connected = False
        self._notify()

    def handle_button(self, button_id: int, pressed: bool) -> None:
        if not self._connected:
            return
        try:
            if pressed:
                self.backend.press_button(button_id)
            else:
                self.backend.release_button(button_id)
        except GamepadUnavailable as error:
            self._connected = False
            self.last_error = str(error)
            self._notify()

    def release_all(self) -> None:
        try:
            self.backend.release_all()
        except GamepadUnavailable:
            pass

    @property
    def pressed(self) -> frozenset[int]:
        return self.backend.pressed
