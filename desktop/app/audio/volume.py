"""System volume control, dispatched to the backend for this platform.

The public names here are stable; which implementation backs them is decided
once, at import time, from ``sys.platform``:

    darwin   app.audio.volume_macos    CoreAudio via ctypes
    win32    app.audio.volume_windows  Core Audio COM via ctypes
    other    no backend; ``supported`` is False and ``error`` says why

Every backend exposes the same surface, so callers never branch on platform.
Nothing here ever falls back to a shell command or a keyboard shortcut.
"""

from __future__ import annotations

import sys

from .volume_macos import (
    VOLUME_INPUT,
    VOLUME_MASTER,
    VOLUME_OUTPUT,
    VolumeTarget,
)

if sys.platform == "win32":
    from .volume_windows import VOLUME_APP, VolumeController
    from .volume_windows import available as _available
    from .volume_windows import per_app_supported as _per_app_supported
elif sys.platform == "darwin":
    from .volume_macos import VolumeController
    from .volume_macos import available as _available
    from .volume_macos import per_app_supported as _per_app_supported

    VOLUME_APP = "app"
else:
    from .volume_macos import VolumeController
    from .volume_macos import available as _available
    from .volume_macos import per_app_supported as _per_app_supported

    VOLUME_APP = "app"


def available() -> bool:
    """True when this platform has a working volume backend."""
    return bool(_available())


def per_app_supported() -> bool:
    """True when per-application volume can actually be controlled."""
    return bool(_per_app_supported())


__all__ = [
    "VolumeController",
    "VolumeTarget",
    "VOLUME_MASTER",
    "VOLUME_OUTPUT",
    "VOLUME_INPUT",
    "VOLUME_APP",
    "available",
    "per_app_supported",
]
