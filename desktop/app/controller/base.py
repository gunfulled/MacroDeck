"""Virtual gamepad abstraction.

One interface, one implementation per operating system. Nothing here sends
keyboard or mouse input: a button either reaches a real virtual controller or
the backend reports that it is unavailable.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..config.model import BUTTON_COUNT


class GamepadUnavailable(RuntimeError):
    """Raised when a backend cannot provide a virtual controller."""


class VirtualGamepad(ABC):
    name = "base"
    is_real = True

    def __init__(self) -> None:
        self._pressed: set[int] = set()

    @property
    @abstractmethod
    def available(self) -> bool:
        """True when this backend can actually create a controller."""

    @property
    @abstractmethod
    def status(self) -> str:
        """Short human-readable state for the UI."""

    @property
    def pressed(self) -> frozenset[int]:
        return frozenset(self._pressed)

    @abstractmethod
    def connect(self) -> None:
        """Create the virtual controller. Raises GamepadUnavailable."""

    @abstractmethod
    def disconnect(self) -> None:
        """Destroy the virtual controller."""

    @abstractmethod
    def _write_state(self, pressed: frozenset[int]) -> None:
        """Push the full button state to the backend."""

    def press_button(self, button_id: int) -> None:
        if not 1 <= button_id <= BUTTON_COUNT:
            raise ValueError(f"button id {button_id} out of range")
        if button_id in self._pressed:
            return
        self._pressed.add(button_id)
        self._write_state(frozenset(self._pressed))

    def release_button(self, button_id: int) -> None:
        if button_id not in self._pressed:
            return
        self._pressed.discard(button_id)
        self._write_state(frozenset(self._pressed))

    def release_all(self) -> None:
        if not self._pressed:
            return
        self._pressed.clear()
        self._write_state(frozenset())
