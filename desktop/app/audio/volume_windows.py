"""System and per-application volume for Windows, via Core Audio.

Uses the Core Audio COM interfaces directly through ctypes, matching how the
macOS backend talks to CoreAudio, so no extra dependency is needed.

Targets are addressed by id, the same scheme the macOS backend uses:

    master                  the default output device
    output:<device name>    a specific render device
    input:<device name>     a specific capture device
    app:<process name>      one application's audio session

Per-application volume is possible on Windows because every audio session
exposes ISimpleAudioVolume. macOS has no public equivalent, which is why
``per_app_supported()`` differs by platform.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import POINTER, byref, c_float, c_int, c_uint32, c_void_p, c_wchar_p
from dataclasses import dataclass

VOLUME_MASTER = "master"
VOLUME_OUTPUT = "output"
VOLUME_INPUT = "input"
VOLUME_APP = "app"

E_RENDER = 0
E_CAPTURE = 1
E_CONSOLE = 0
DEVICE_STATE_ACTIVE = 0x00000001
CLSCTX_ALL = 23
STGM_READ = 0
COINIT_APARTMENTTHREADED = 0x2
RPC_E_CHANGED_MODE = -2147417850  # 0x80010106
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
VT_LPWSTR = 31


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    def __init__(self, text: str) -> None:
        super().__init__()
        parts = text.strip("{}").split("-")
        self.Data1 = int(parts[0], 16)
        self.Data2 = int(parts[1], 16)
        self.Data3 = int(parts[2], 16)
        tail = parts[3] + parts[4]
        for index, byte in enumerate(bytes.fromhex(tail)):
            self.Data4[index] = byte


class PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", GUID), ("pid", ctypes.c_uint32)]

    def __init__(self, fmtid: str, pid: int) -> None:
        super().__init__()
        self.fmtid = GUID(fmtid)
        self.pid = pid


class PROPVARIANT(ctypes.Structure):
    """Only the LPWSTR arm is read, which is all a friendly name needs."""

    _fields_ = [
        ("vt", ctypes.c_uint16),
        ("wReserved1", ctypes.c_uint16),
        ("wReserved2", ctypes.c_uint16),
        ("wReserved3", ctypes.c_uint16),
        ("pwszVal", c_void_p),
        ("_padding", c_void_p),
    ]


CLSID_MMDeviceEnumerator = "{BCDE0395-E52F-467C-8E3D-C4579291692E}"
IID_IMMDeviceEnumerator = "{A95664D2-9614-4F35-A746-DE8DB63617E6}"
IID_IAudioEndpointVolume = "{5CDF2C82-841E-4546-9722-0CF74078229A}"
IID_IAudioSessionManager2 = "{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}"
IID_IAudioSessionControl2 = "{BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D}"
IID_ISimpleAudioVolume = "{87CE5498-68D6-44E5-9215-6DA47EF883D8}"
IID_IPropertyStore = "{886D8EEB-8CF2-4446-8D02-CDBAA1DBDCF99}"

PKEY_Device_FriendlyName = ("{A45C254E-DF1C-4EFD-8020-67D146A850E0}", 14)

# IAudioEndpointVolume vtable indices, after the three IUnknown slots.
EPV_SET_SCALAR = 7
EPV_GET_SCALAR = 9

# IMMDeviceEnumerator
ENUM_DEVICE_ENDPOINTS = 3
ENUM_DEFAULT_ENDPOINT = 4

# IMMDeviceCollection
COLLECTION_COUNT = 3
COLLECTION_ITEM = 4

# IMMDevice
DEVICE_ACTIVATE = 3
DEVICE_OPEN_PROPERTY_STORE = 4

# IPropertyStore
STORE_GET_VALUE = 5

# IAudioSessionManager2
MANAGER_SESSION_ENUMERATOR = 5

# IAudioSessionEnumerator
SESSION_COUNT = 3
SESSION_ITEM = 4

# IAudioSessionControl2
CONTROL_GET_PROCESS_ID = 14

# ISimpleAudioVolume
SIMPLE_SET_VOLUME = 3
SIMPLE_GET_VOLUME = 4


@dataclass(frozen=True)
class VolumeTarget:
    id: str
    label: str
    kind: str

    @property
    def is_master(self) -> bool:
        return self.kind == VOLUME_MASTER


def per_app_supported() -> bool:
    """Windows exposes ISimpleAudioVolume per session, so this is real."""
    return True


def available() -> bool:
    return sys.platform == "win32"


def _method(pointer: c_void_p, index: int, restype, *argtypes):
    """Bind one COM vtable slot. The first argument is always the this pointer."""
    vtable = ctypes.cast(pointer, POINTER(POINTER(c_void_p)))[0]
    prototype = ctypes.WINFUNCTYPE(restype, c_void_p, *argtypes)
    return prototype(vtable[index])


def _release(pointer: c_void_p) -> None:
    if not pointer:
        return
    try:
        _method(pointer, 2, ctypes.c_ulong)(pointer)
    except Exception:  # noqa: BLE001 - releasing must never raise
        pass


def _failed(hr: int) -> bool:
    return hr < 0


class _CoreAudio:
    """Thin wrapper over the handful of Core Audio calls this app needs."""

    def __init__(self) -> None:
        self.ole32 = ctypes.WinDLL("ole32")
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        self.ole32.CoInitializeEx.argtypes = [c_void_p, ctypes.c_ulong]
        self.ole32.CoInitializeEx.restype = ctypes.c_long
        self.ole32.CoUninitialize.argtypes = []
        self.ole32.CoCreateInstance.argtypes = [
            POINTER(GUID), c_void_p, ctypes.c_ulong, POINTER(GUID), POINTER(c_void_p),
        ]
        self.ole32.CoCreateInstance.restype = ctypes.c_long
        self.ole32.CoTaskMemFree.argtypes = [c_void_p]
        self.ole32.CoTaskMemFree.restype = None

        self.kernel32.OpenProcess.argtypes = [ctypes.c_ulong, c_int, ctypes.c_ulong]
        self.kernel32.OpenProcess.restype = c_void_p
        self.kernel32.QueryFullProcessImageNameW.argtypes = [
            c_void_p, ctypes.c_ulong, c_wchar_p, POINTER(ctypes.c_ulong),
        ]
        self.kernel32.QueryFullProcessImageNameW.restype = c_int
        self.kernel32.CloseHandle.argtypes = [c_void_p]
        self.kernel32.CloseHandle.restype = c_int

        self._com_ready = False
        self._com_owned = False
        hr = self.ole32.CoInitializeEx(None, COINIT_APARTMENTTHREADED)
        if hr in (0, 1):
            # S_OK or S_FALSE: this thread now holds a COM reference that must
            # be balanced by exactly one CoUninitialize.
            self._com_ready = True
            self._com_owned = True
        elif hr == RPC_E_CHANGED_MODE:
            # Another apartment is already active on this thread. COM is usable
            # but this call did not initialise it, so CoUninitialize must NOT be
            # called: an unbalanced call corrupts teardown and aborts the
            # process with 0xc0000409.
            self._com_ready = True
            self._com_owned = False

        self._enumerator: c_void_p | None = None

    def close(self) -> None:
        if self._enumerator:
            _release(self._enumerator)
            self._enumerator = None
        if self._com_owned:
            self.ole32.CoUninitialize()
            self._com_owned = False
        self._com_ready = False

    # -- device enumeration -------------------------------------------------

    def enumerator(self) -> c_void_p:
        if self._enumerator:
            return self._enumerator

        clsid = GUID(CLSID_MMDeviceEnumerator)
        iid = GUID(IID_IMMDeviceEnumerator)
        pointer = c_void_p()
        hr = self.ole32.CoCreateInstance(
            byref(clsid), None, CLSCTX_ALL, byref(iid), byref(pointer)
        )
        if _failed(hr) or not pointer:
            raise OSError(f"CoCreateInstance(MMDeviceEnumerator) failed: 0x{hr & 0xFFFFFFFF:08X}")

        self._enumerator = pointer
        return pointer

    def default_device(self, flow: int) -> c_void_p | None:
        device = c_void_p()
        hr = _method(
            self.enumerator(), ENUM_DEFAULT_ENDPOINT, ctypes.c_long,
            c_int, c_int, POINTER(c_void_p),
        )(self.enumerator(), flow, E_CONSOLE, byref(device))
        if _failed(hr) or not device:
            return None
        return device

    def devices(self, flow: int) -> list[c_void_p]:
        collection = c_void_p()
        hr = _method(
            self.enumerator(), ENUM_DEVICE_ENDPOINTS, ctypes.c_long,
            c_int, c_uint32, POINTER(c_void_p),
        )(self.enumerator(), flow, DEVICE_STATE_ACTIVE, byref(collection))
        if _failed(hr) or not collection:
            return []

        found: list[c_void_p] = []
        try:
            count = c_uint32(0)
            hr = _method(collection, COLLECTION_COUNT, ctypes.c_long, POINTER(c_uint32))(
                collection, byref(count)
            )
            if _failed(hr):
                return []

            for index in range(count.value):
                device = c_void_p()
                hr = _method(
                    collection, COLLECTION_ITEM, ctypes.c_long,
                    c_uint32, POINTER(c_void_p),
                )(collection, index, byref(device))
                if not _failed(hr) and device:
                    found.append(device)
        finally:
            _release(collection)
        return found

    def device_name(self, device: c_void_p) -> str:
        store = c_void_p()
        hr = _method(
            device, DEVICE_OPEN_PROPERTY_STORE, ctypes.c_long,
            ctypes.c_ulong, POINTER(c_void_p),
        )(device, STGM_READ, byref(store))
        if _failed(hr) or not store:
            return "Unknown device"

        try:
            key = PROPERTYKEY(*PKEY_Device_FriendlyName)
            value = PROPVARIANT()
            hr = _method(
                store, STORE_GET_VALUE, ctypes.c_long,
                POINTER(PROPERTYKEY), POINTER(PROPVARIANT),
            )(store, byref(key), byref(value))
            if _failed(hr) or value.vt != VT_LPWSTR or not value.pwszVal:
                return "Unknown device"
            try:
                return ctypes.cast(value.pwszVal, c_wchar_p).value or "Unknown device"
            finally:
                self.ole32.CoTaskMemFree(value.pwszVal)
        finally:
            _release(store)

    # -- endpoint volume ----------------------------------------------------

    def endpoint_volume(self, device: c_void_p) -> c_void_p | None:
        iid = GUID(IID_IAudioEndpointVolume)
        interface = c_void_p()
        hr = _method(
            device, DEVICE_ACTIVATE, ctypes.c_long,
            POINTER(GUID), ctypes.c_ulong, c_void_p, POINTER(c_void_p),
        )(device, byref(iid), CLSCTX_ALL, None, byref(interface))
        if _failed(hr) or not interface:
            return None
        return interface

    def get_scalar(self, volume: c_void_p) -> float | None:
        level = c_float(0.0)
        hr = _method(volume, EPV_GET_SCALAR, ctypes.c_long, POINTER(c_float))(
            volume, byref(level)
        )
        return None if _failed(hr) else float(level.value)

    def set_scalar(self, volume: c_void_p, level: float) -> bool:
        level = max(0.0, min(1.0, level))
        hr = _method(volume, EPV_SET_SCALAR, ctypes.c_long, c_float, c_void_p)(
            volume, c_float(level), None
        )
        return not _failed(hr)

    # -- per-application sessions -------------------------------------------

    def session_volumes(self, device: c_void_p) -> list[tuple[str, c_void_p]]:
        """Return (process name, ISimpleAudioVolume) for each active session."""
        iid = GUID(IID_IAudioSessionManager2)
        manager = c_void_p()
        hr = _method(
            device, DEVICE_ACTIVATE, ctypes.c_long,
            POINTER(GUID), ctypes.c_ulong, c_void_p, POINTER(c_void_p),
        )(device, byref(iid), CLSCTX_ALL, None, byref(manager))
        if _failed(hr) or not manager:
            return []

        found: list[tuple[str, c_void_p]] = []
        try:
            sessions = c_void_p()
            hr = _method(
                manager, MANAGER_SESSION_ENUMERATOR, ctypes.c_long, POINTER(c_void_p)
            )(manager, byref(sessions))
            if _failed(hr) or not sessions:
                return []

            try:
                count = c_int(0)
                hr = _method(sessions, SESSION_COUNT, ctypes.c_long, POINTER(c_int))(
                    sessions, byref(count)
                )
                if _failed(hr):
                    return []

                for index in range(count.value):
                    control = c_void_p()
                    hr = _method(
                        sessions, SESSION_ITEM, ctypes.c_long,
                        c_int, POINTER(c_void_p),
                    )(sessions, index, byref(control))
                    if _failed(hr) or not control:
                        continue

                    simple = self._simple_volume(control)
                    if simple is None:
                        _release(control)
                        continue
                    found.append((self._process_name(control), simple))
                    _release(control)
            finally:
                _release(sessions)
        finally:
            _release(manager)
        return found

    def _simple_volume(self, control: c_void_p) -> c_void_p | None:
        iid = GUID(IID_ISimpleAudioVolume)
        simple = c_void_p()
        hr = _method(
            control, 0, ctypes.c_long,
            POINTER(GUID), POINTER(c_void_p),
        )(control, byref(iid), byref(simple))
        if _failed(hr) or not simple:
            return None
        return simple

    def _process_name(self, control: c_void_p) -> str:
        iid = GUID(IID_IAudioSessionControl2)
        extended = c_void_p()
        hr = _method(
            control, 0, ctypes.c_long, POINTER(GUID), POINTER(c_void_p)
        )(control, byref(iid), byref(extended))
        if _failed(hr) or not extended:
            return "System sounds"

        try:
            pid = c_uint32(0)
            hr = _method(
                extended, CONTROL_GET_PROCESS_ID, ctypes.c_long, POINTER(c_uint32)
            )(extended, byref(pid))
            if _failed(hr) or pid.value == 0:
                return "System sounds"
            return self._image_name(pid.value)
        finally:
            _release(extended)

    def _image_name(self, pid: int) -> str:
        handle = self.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid)
        if not handle:
            return f"Process {pid}"

        try:
            size = ctypes.c_ulong(1024)
            buffer = ctypes.create_unicode_buffer(size.value)
            if not self.kernel32.QueryFullProcessImageNameW(
                handle, 0, buffer, byref(size)
            ):
                return f"Process {pid}"
            path = buffer.value
            return path.rsplit("\\", 1)[-1] or f"Process {pid}"
        finally:
            self.kernel32.CloseHandle(handle)


class VolumeController:
    """Reads and sets volume by target id such as 'output:Speakers'."""

    def __init__(self) -> None:
        self._core: _CoreAudio | None = None
        self._error: str | None = None
        self._app_cache: dict[str, c_void_p] = {}

        if not available():
            self._error = "volume control is only implemented for macOS and Windows"
            return

        try:
            self._core = _CoreAudio()
        except OSError as error:
            self._error = f"Core Audio unavailable: {error}"

    @property
    def error(self) -> str | None:
        return self._error

    @property
    def supported(self) -> bool:
        return self._core is not None

    def close(self) -> None:
        if getattr(self, "_closed", False):
            return
        self._closed = True
        for simple in self._app_cache.values():
            _release(simple)
        self._app_cache.clear()
        if self._core is not None:
            self._core.close()

    def __del__(self) -> None:
        # COM interfaces must be released before the apartment is torn down.
        # close() is the supported path; this only catches a dropped reference.
        try:
            self.close()
        except Exception:  # noqa: BLE001 - teardown must never raise
            pass

    def targets(self) -> list[VolumeTarget]:
        if self._core is None:
            return []

        found: list[VolumeTarget] = [
            VolumeTarget(VOLUME_MASTER, "Master volume", VOLUME_MASTER)
        ]

        for kind, flow in ((VOLUME_OUTPUT, E_RENDER), (VOLUME_INPUT, E_CAPTURE)):
            for device in self._core.devices(flow):
                try:
                    name = self._core.device_name(device)
                finally:
                    _release(device)
                found.append(VolumeTarget(f"{kind}:{name}", name, kind))

        for name in self._app_names():
            found.append(VolumeTarget(f"{VOLUME_APP}:{name}", name, VOLUME_APP))

        return found

    def _app_names(self) -> list[str]:
        if self._core is None:
            return []

        device = self._core.default_device(E_RENDER)
        if device is None:
            return []

        names: list[str] = []
        try:
            for name, simple in self._core.session_volumes(device):
                _release(simple)
                if name not in names:
                    names.append(name)
        finally:
            _release(device)
        return sorted(names)

    def _endpoint(self, target_id: str) -> c_void_p | None:
        """Resolve a device target to an IAudioEndpointVolume."""
        if self._core is None:
            return None

        if target_id == VOLUME_MASTER:
            device = self._core.default_device(E_RENDER)
            if device is None:
                return None
            try:
                return self._core.endpoint_volume(device)
            finally:
                _release(device)

        kind, _, name = target_id.partition(":")
        flow = E_CAPTURE if kind == VOLUME_INPUT else E_RENDER

        for device in self._core.devices(flow):
            try:
                if self._core.device_name(device) != name:
                    continue
                return self._core.endpoint_volume(device)
            finally:
                _release(device)

        # Device vanished: fall back to the system default for that direction.
        device = self._core.default_device(flow)
        if device is None:
            return None
        try:
            return self._core.endpoint_volume(device)
        finally:
            _release(device)

    def _app_volume(self, target_id: str) -> c_void_p | None:
        if self._core is None:
            return None

        cached = self._app_cache.get(target_id)
        if cached:
            return cached

        _, _, name = target_id.partition(":")
        device = self._core.default_device(E_RENDER)
        if device is None:
            return None

        try:
            for session_name, simple in self._core.session_volumes(device):
                if session_name == name:
                    self._app_cache[target_id] = simple
                    return simple
                _release(simple)
        finally:
            _release(device)
        return None

    def get(self, target_id: str) -> int | None:
        """Current level as 0-100, or None when the target cannot report one."""
        if self._core is None:
            return None

        if target_id.startswith(f"{VOLUME_APP}:"):
            simple = self._app_volume(target_id)
            if simple is None:
                return None
            level = c_float(0.0)
            hr = _method(simple, SIMPLE_GET_VOLUME, ctypes.c_long, POINTER(c_float))(
                simple, byref(level)
            )
            return None if _failed(hr) else int(round(level.value * 100))

        endpoint = self._endpoint(target_id)
        if endpoint is None:
            return None
        try:
            level = self._core.get_scalar(endpoint)
        finally:
            _release(endpoint)
        return None if level is None else int(round(level * 100))

    def set(self, target_id: str, percent: int) -> bool:
        if self._core is None:
            return False

        percent = max(0, min(100, int(percent)))

        if target_id.startswith(f"{VOLUME_APP}:"):
            simple = self._app_volume(target_id)
            if simple is None:
                return False
            hr = _method(
                simple, SIMPLE_SET_VOLUME, ctypes.c_long, c_float, c_void_p
            )(simple, c_float(percent / 100.0), None)
            return not _failed(hr)

        endpoint = self._endpoint(target_id)
        if endpoint is None:
            return False
        try:
            return self._core.set_scalar(endpoint, percent / 100.0)
        finally:
            _release(endpoint)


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
