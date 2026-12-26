"""System volume control for macOS, via CoreAudio.

Uses CoreAudio directly so output devices, input devices and the master level
can all be read and set without shelling out per change.

Per-application volume is deliberately absent: macOS exposes no public API for
it, and doing it needs a virtual audio driver such as Background Music or
SoundSource. ``per_app_supported()`` reports that honestly rather than
pretending the control exists. Windows does support it; see ``volume_windows``.
"""

from __future__ import annotations

import ctypes
import subprocess
import sys
from dataclasses import dataclass

CORE_AUDIO = "/System/Library/Frameworks/CoreAudio.framework/CoreAudio"
CORE_FOUNDATION = "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"

K_OBJECT_SYSTEM = 1

SCOPE_GLOBAL = 0x676C6F62   # 'glob'
SCOPE_OUTPUT = 0x6F757470   # 'outp'
SCOPE_INPUT = 0x696E7074    # 'inpt'

ELEMENT_MAIN = 0
ELEMENT_CHANNELS = (0, 1, 2)

PROP_DEFAULT_OUTPUT = 0x644F7574   # 'dOut'
PROP_DEFAULT_INPUT = 0x64496E20    # 'dIn '
PROP_DEVICES = 0x64657623          # 'dev#'
PROP_VOLUME_SCALAR = 0x766F6C6D    # 'volm'
PROP_NAME = 0x6C6E616D             # 'lnam'

K_CF_STRING_ENCODING_UTF8 = 0x08000100

VOLUME_MASTER = "master"
VOLUME_OUTPUT = "output"
VOLUME_INPUT = "input"


class AudioObjectPropertyAddress(ctypes.Structure):
    _fields_ = [
        ("mSelector", ctypes.c_uint32),
        ("mScope", ctypes.c_uint32),
        ("mElement", ctypes.c_uint32),
    ]


@dataclass(frozen=True)
class VolumeTarget:
    id: str
    label: str
    kind: str

    @property
    def is_master(self) -> bool:
        return self.kind == VOLUME_MASTER


def per_app_supported() -> bool:
    """macOS has no public per-application volume API."""
    return False


def available() -> bool:
    return sys.platform == "darwin"


class _CoreAudio:
    def __init__(self) -> None:
        self.lib = ctypes.CDLL(CORE_AUDIO)
        self.cf = ctypes.CDLL(CORE_FOUNDATION)

        addr = ctypes.POINTER(AudioObjectPropertyAddress)

        self.lib.AudioObjectGetPropertyDataSize.argtypes = [
            ctypes.c_uint32, addr, ctypes.c_uint32, ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        self.lib.AudioObjectGetPropertyDataSize.restype = ctypes.c_int32

        self.lib.AudioObjectGetPropertyData.argtypes = [
            ctypes.c_uint32, addr, ctypes.c_uint32, ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p,
        ]
        self.lib.AudioObjectGetPropertyData.restype = ctypes.c_int32

        self.lib.AudioObjectSetPropertyData.argtypes = [
            ctypes.c_uint32, addr, ctypes.c_uint32, ctypes.c_void_p,
            ctypes.c_uint32, ctypes.c_void_p,
        ]
        self.lib.AudioObjectSetPropertyData.restype = ctypes.c_int32

        self.lib.AudioObjectHasProperty.argtypes = [ctypes.c_uint32, addr]
        self.lib.AudioObjectHasProperty.restype = ctypes.c_bool

        self.cf.CFStringGetLength.argtypes = [ctypes.c_void_p]
        self.cf.CFStringGetLength.restype = ctypes.c_long
        self.cf.CFStringGetMaximumSizeForEncoding.argtypes = [
            ctypes.c_long, ctypes.c_uint32,
        ]
        self.cf.CFStringGetMaximumSizeForEncoding.restype = ctypes.c_long
        self.cf.CFStringGetCString.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32,
        ]
        self.cf.CFStringGetCString.restype = ctypes.c_bool

    @staticmethod
    def address(selector: int, scope: int, element: int) -> AudioObjectPropertyAddress:
        return AudioObjectPropertyAddress(selector, scope, element)

    def has_property(self, obj: int, selector: int, scope: int, element: int) -> bool:
        addr = self.address(selector, scope, element)
        return bool(self.lib.AudioObjectHasProperty(obj, ctypes.byref(addr)))

    def uint32(self, obj: int, selector: int, scope: int = SCOPE_GLOBAL) -> int | None:
        addr = self.address(selector, scope, ELEMENT_MAIN)
        size = ctypes.c_uint32(ctypes.sizeof(ctypes.c_uint32))
        value = ctypes.c_uint32(0)
        status = self.lib.AudioObjectGetPropertyData(
            obj, ctypes.byref(addr), 0, None, ctypes.byref(size), ctypes.byref(value)
        )
        return value.value if status == 0 else None

    def object_list(self, obj: int, selector: int) -> list[int]:
        addr = self.address(selector, SCOPE_GLOBAL, ELEMENT_MAIN)
        size = ctypes.c_uint32(0)
        status = self.lib.AudioObjectGetPropertyDataSize(
            obj, ctypes.byref(addr), 0, None, ctypes.byref(size)
        )
        if status != 0 or size.value == 0:
            return []

        count = size.value // ctypes.sizeof(ctypes.c_uint32)
        buffer = (ctypes.c_uint32 * count)()
        status = self.lib.AudioObjectGetPropertyData(
            obj, ctypes.byref(addr), 0, None, ctypes.byref(size), buffer
        )
        if status != 0:
            return []
        return list(buffer)

    def name(self, obj: int) -> str:
        addr = self.address(PROP_NAME, SCOPE_GLOBAL, ELEMENT_MAIN)
        size = ctypes.c_uint32(ctypes.sizeof(ctypes.c_void_p))
        ref = ctypes.c_void_p()
        status = self.lib.AudioObjectGetPropertyData(
            obj, ctypes.byref(addr), 0, None, ctypes.byref(size), ctypes.byref(ref)
        )
        if status != 0 or not ref.value:
            return f"Device {obj}"

        length = self.cf.CFStringGetLength(ref)
        capacity = self.cf.CFStringGetMaximumSizeForEncoding(
            length, K_CF_STRING_ENCODING_UTF8
        ) + 1
        buffer = ctypes.create_string_buffer(capacity)
        if not self.cf.CFStringGetCString(
            ref, buffer, capacity, K_CF_STRING_ENCODING_UTF8
        ):
            return f"Device {obj}"
        return buffer.value.decode("utf-8", "replace")

    def volume_elements(self, obj: int, scope: int) -> list[int]:
        return [
            element
            for element in ELEMENT_CHANNELS
            if self.has_property(obj, PROP_VOLUME_SCALAR, scope, element)
        ]

    def get_volume(self, obj: int, scope: int) -> float | None:
        for element in self.volume_elements(obj, scope):
            addr = self.address(PROP_VOLUME_SCALAR, scope, element)
            size = ctypes.c_uint32(ctypes.sizeof(ctypes.c_float))
            value = ctypes.c_float(0.0)
            status = self.lib.AudioObjectGetPropertyData(
                obj, ctypes.byref(addr), 0, None,
                ctypes.byref(size), ctypes.byref(value),
            )
            if status == 0:
                return float(value.value)
        return None

    def set_volume(self, obj: int, scope: int, level: float) -> bool:
        level = max(0.0, min(1.0, level))
        applied = False
        for element in self.volume_elements(obj, scope):
            addr = self.address(PROP_VOLUME_SCALAR, scope, element)
            value = ctypes.c_float(level)
            status = self.lib.AudioObjectSetPropertyData(
                obj, ctypes.byref(addr), 0, None,
                ctypes.sizeof(ctypes.c_float), ctypes.byref(value),
            )
            applied = applied or status == 0
        return applied


class VolumeController:
    """Reads and sets volume by target id such as 'output:Built-in Output'."""

    def __init__(self) -> None:
        self._core: _CoreAudio | None = None
        self._error: str | None = None

        if not available():
            self._error = "volume control is only implemented for macOS"
            return

        try:
            self._core = _CoreAudio()
        except OSError as error:
            self._error = f"CoreAudio unavailable: {error}"

    @property
    def error(self) -> str | None:
        return self._error

    @property
    def supported(self) -> bool:
        return self._core is not None

    def close(self) -> None:
        """Release the backend. CoreAudio needs no teardown; kept for parity."""
        self._core = None

    def targets(self) -> list[VolumeTarget]:
        if self._core is None:
            return []

        found: list[VolumeTarget] = [
            VolumeTarget(VOLUME_MASTER, "Master volume", VOLUME_MASTER)
        ]

        for kind, scope in ((VOLUME_OUTPUT, SCOPE_OUTPUT), (VOLUME_INPUT, SCOPE_INPUT)):
            for obj in self._core.object_list(K_OBJECT_SYSTEM, PROP_DEVICES):
                if not self._core.volume_elements(obj, scope):
                    continue
                name = self._core.name(obj)
                found.append(VolumeTarget(f"{kind}:{name}", name, kind))

        return found

    def _resolve(self, target_id: str) -> tuple[int, int] | None:
        if self._core is None:
            return None

        if target_id == VOLUME_MASTER:
            obj = self._core.uint32(K_OBJECT_SYSTEM, PROP_DEFAULT_OUTPUT)
            return (obj, SCOPE_OUTPUT) if obj else None

        kind, _, name = target_id.partition(":")
        scope = SCOPE_OUTPUT if kind == VOLUME_OUTPUT else SCOPE_INPUT

        for obj in self._core.object_list(K_OBJECT_SYSTEM, PROP_DEVICES):
            if self._core.name(obj) == name and self._core.volume_elements(obj, scope):
                return obj, scope

        # Device vanished: fall back to the system default for that direction.
        selector = PROP_DEFAULT_OUTPUT if scope == SCOPE_OUTPUT else PROP_DEFAULT_INPUT
        obj = self._core.uint32(K_OBJECT_SYSTEM, selector)
        return (obj, scope) if obj else None

    def get(self, target_id: str) -> int | None:
        """Current level as 0-100, or None when the target cannot report one."""
        if self._core is None:
            return None

        resolved = self._resolve(target_id)
        if resolved is None:
            return None

        obj, scope = resolved
        level = self._core.get_volume(obj, scope)
        if level is None:
            return None
        return int(round(level * 100))

    def set(self, target_id: str, percent: int) -> bool:
        if self._core is None:
            return False

        percent = max(0, min(100, int(percent)))
        resolved = self._resolve(target_id)
        if resolved is None:
            return False

        obj, scope = resolved
        if self._core.set_volume(obj, scope, percent / 100.0):
            return True

        # Some devices expose no volume property; the system mixer still can.
        if target_id == VOLUME_MASTER:
            return self._osascript(percent)
        return False

    @staticmethod
    def _osascript(percent: int) -> bool:
        try:
            result = subprocess.run(
                ["osascript", "-e", f"set volume output volume {percent}"],
                capture_output=True, timeout=5, check=False,
            )
            return result.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False


__all__ = [
    "VolumeController",
    "VolumeTarget",
    "VOLUME_MASTER",
    "VOLUME_OUTPUT",
    "VOLUME_INPUT",
    "available",
    "per_app_supported",
]
