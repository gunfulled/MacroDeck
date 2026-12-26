"""Native window chrome that Qt does not expose.

On Windows the title bar is drawn by DWM and stays light over a dark window
unless the app asks for the immersive dark mode attribute. Qt has no API for
this, so it is set through dwmapi directly. Every call is best-effort: a failure
leaves the standard title bar rather than breaking startup.
"""

from __future__ import annotations

import ctypes
import sys

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_USE_IMMERSIVE_DARK_MODE_LEGACY = 19
DWMWA_CAPTION_COLOR = 35
DWMWA_BORDER_COLOR = 34

# #0f1115 as a COLORREF (0x00BBGGRR), matching the window background.
CAPTION_COLOUR = 0x0015110F
BORDER_COLOUR = 0x00362C27


def _dwm_set(hwnd: int, attribute: int, value, size: int) -> bool:
    try:
        dwmapi = ctypes.WinDLL("dwmapi")
    except OSError:
        return False

    try:
        result = dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), ctypes.c_uint(attribute),
            ctypes.byref(value), ctypes.c_uint(size),
        )
    except Exception:  # noqa: BLE001 - chrome is cosmetic, never fatal
        return False
    return result == 0


def apply_native_chrome(window) -> bool:
    """Darken the Windows title bar to match the app. True when applied."""
    if sys.platform != "win32":
        return False

    try:
        hwnd = int(window.winId())
    except Exception:  # noqa: BLE001 - no native handle yet
        return False

    enabled = ctypes.c_int(1)
    applied = _dwm_set(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, enabled, ctypes.sizeof(enabled))
    if not applied:
        # Windows 10 builds before 2004 used attribute 19 for the same setting.
        applied = _dwm_set(
            hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE_LEGACY, enabled, ctypes.sizeof(enabled)
        )

    caption = ctypes.c_uint(CAPTION_COLOUR)
    _dwm_set(hwnd, DWMWA_CAPTION_COLOR, caption, ctypes.sizeof(caption))

    border = ctypes.c_uint(BORDER_COLOUR)
    _dwm_set(hwnd, DWMWA_BORDER_COLOR, border, ctypes.sizeof(border))

    return applied


__all__ = ["apply_native_chrome"]
