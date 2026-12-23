"""No-op backend used when no virtual controller is available.

It exists so the serial link, the editor and the tester can be exercised
without a gamepad. It never claims to be a real controller.
"""

from __future__ import annotations

from .base import VirtualGamepad


class NullGamepad(VirtualGamepad):
    name = "none"
    is_real = False

    def __init__(self, reason: str = "No virtual controller backend") -> None:
        super().__init__()
        self._reason = reason
        self._connected = False

    @property
    def available(self) -> bool:
        return True

    @property
    def status(self) -> str:
        if self._connected:
            return f"{self._reason} (input not delivered to any game)"
        return self._reason

    def connect(self) -> None:
        self._connected = True

    def disconnect(self) -> None:
        self._pressed.clear()
        self._connected = False

    def _write_state(self, pressed: frozenset[int]) -> None:
        return
