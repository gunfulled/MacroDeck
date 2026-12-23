"""macOS virtual gamepad via IOHIDUserDevice.

This is a real implementation, not a stub. It builds a 24-button HID gamepad
report descriptor, creates the device with IOHIDUserDeviceCreate, schedules it on
a dedicated CFRunLoop thread and pushes input reports with
IOHIDUserDeviceHandleReport.

It only works when the process carries the restricted entitlement
com.apple.developer.hid.virtual.device. Without it IOHIDUserDeviceCreate returns
NULL, which is what happens on an unsigned development build. The backend then
reports that precisely instead of falling back to keyboard input.

To enable it: join the Apple Developer Program, request the entitlement under
Capability Requests, add it to the app's entitlements plist and sign with a
Developer ID identity. No code change is needed here.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import sys
import threading

from .base import GamepadUnavailable, VirtualGamepad

ENTITLEMENT = "com.apple.developer.hid.virtual.device"

REASON = (
    "macOS refused the virtual HID device: IOHIDUserDeviceCreate returned NULL. "
    f"The process needs the restricted entitlement {ENTITLEMENT}, which Apple "
    "grants per application."
)

VENDOR_ID = 0x1209
PRODUCT_ID = 0x0001
PRODUCT = "MacroDeck Virtual Gamepad"
MANUFACTURER = "MacroDeck"

# 24 buttons, 1 bit each, plus 8 bits of padding: a 4-byte input report.
REPORT_DESCRIPTOR = bytes(
    [
        0x05, 0x01,        # Usage Page (Generic Desktop)
        0x09, 0x05,        # Usage (Game Pad)
        0xA1, 0x01,        # Collection (Application)
        0x05, 0x09,        #   Usage Page (Button)
        0x19, 0x01,        #   Usage Minimum (Button 1)
        0x29, 0x18,        #   Usage Maximum (Button 24)
        0x15, 0x00,        #   Logical Minimum (0)
        0x25, 0x01,        #   Logical Maximum (1)
        0x75, 0x01,        #   Report Size (1)
        0x95, 0x18,        #   Report Count (24)
        0x81, 0x02,        #   Input (Data, Variable, Absolute)
        0x95, 0x08,        #   Report Count (8)
        0x81, 0x03,        #   Input (Constant) padding
        0xC0,              # End Collection
    ]
)

REPORT_LENGTH = 4

def _load(name: str):
    """Load a framework, or return None when it is not present.

    Importing this module must never fail: manager.py probes it on every
    platform, and on Windows ctypes.util.find_library returns None, which
    CDLL rejects with a TypeError.
    """
    if sys.platform != "darwin":
        return None
    path = ctypes.util.find_library(name)
    if not path:
        return None
    try:
        return ctypes.CDLL(path)
    except OSError:
        return None


_cf = _load("CoreFoundation")
_iokit = _load("IOKit")

CFIndex = ctypes.c_long
CFTypeRef = ctypes.c_void_p
CFAllocatorRef = ctypes.c_void_p
CFStringRef = ctypes.c_void_p
CFDataRef = ctypes.c_void_p
CFDictionaryRef = ctypes.c_void_p
CFRunLoopRef = ctypes.c_void_p
CFRunLoopMode = ctypes.c_void_p

kCFAllocatorDefault = CFAllocatorRef(0)
kCFStringEncodingUTF8 = 0x08000100
kCFNumberSInt32Type = 3

_kCFRunLoopDefaultMode = None

if _cf is not None and _iokit is not None:
    _kCFRunLoopDefaultMode = CFRunLoopMode.in_dll(_cf, "kCFRunLoopDefaultMode")

    _cf.CFStringCreateWithCString.restype = CFStringRef
    _cf.CFStringCreateWithCString.argtypes = [CFAllocatorRef, ctypes.c_char_p, ctypes.c_uint32]
    _cf.CFNumberCreate.restype = ctypes.c_void_p
    _cf.CFNumberCreate.argtypes = [CFAllocatorRef, ctypes.c_int, ctypes.c_void_p]
    _cf.CFDataCreate.restype = CFDataRef
    _cf.CFDataCreate.argtypes = [CFAllocatorRef, ctypes.c_char_p, CFIndex]
    _cf.CFDictionaryCreate.restype = CFDictionaryRef
    _cf.CFDictionaryCreate.argtypes = [
        CFAllocatorRef,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
        CFIndex,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    _cf.CFRelease.argtypes = [CFTypeRef]
    _cf.CFRunLoopGetCurrent.restype = CFRunLoopRef
    _cf.CFRunLoopRun.argtypes = []
    _cf.CFRunLoopStop.argtypes = [CFRunLoopRef]

    _iokit.IOHIDUserDeviceCreate.restype = ctypes.c_void_p
    _iokit.IOHIDUserDeviceCreate.argtypes = [CFAllocatorRef, CFDictionaryRef]
    _iokit.IOHIDUserDeviceScheduleWithRunLoop.argtypes = [ctypes.c_void_p, CFRunLoopRef, CFRunLoopMode]
    _iokit.IOHIDUserDeviceUnscheduleFromRunLoop.argtypes = [ctypes.c_void_p, CFRunLoopRef, CFRunLoopMode]
    _iokit.IOHIDUserDeviceHandleReport.restype = ctypes.c_bool
    _iokit.IOHIDUserDeviceHandleReport.argtypes = [ctypes.c_void_p, ctypes.c_char_p, CFIndex]


def _cfstring(text: str) -> CFStringRef:
    return _cf.CFStringCreateWithCString(kCFAllocatorDefault, text.encode("utf-8"), kCFStringEncodingUTF8)


def _cfnumber(value: int) -> ctypes.c_void_p:
    number = ctypes.c_int32(value)
    return _cf.CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, ctypes.byref(number))


def _cfdict(pairs: list[tuple[int, int]]) -> CFDictionaryRef:
    keys = (ctypes.c_void_p * len(pairs))()
    values = (ctypes.c_void_p * len(pairs))()
    for index, (key, value) in enumerate(pairs):
        keys[index] = key
        values[index] = value
    return _cf.CFDictionaryCreate(
        kCFAllocatorDefault, keys, values, len(pairs), None, None
    )


def _build_properties() -> tuple[CFDictionaryRef, list[int]]:
    descriptor = ctypes.create_string_buffer(REPORT_DESCRIPTOR, len(REPORT_DESCRIPTOR))
    owned = [
        _cfstring("Transport"),
        _cfstring("Virtual"),
        _cfstring("VendorID"),
        _cfnumber(VENDOR_ID),
        _cfstring("ProductID"),
        _cfnumber(PRODUCT_ID),
        _cfstring("VersionNumber"),
        _cfnumber(1),
        _cfstring("Product"),
        _cfstring(PRODUCT),
        _cfstring("Manufacturer"),
        _cfstring(MANUFACTURER),
        _cfstring("PrimaryUsagePage"),
        _cfnumber(0x01),
        _cfstring("PrimaryUsage"),
        _cfnumber(0x05),
        _cfstring("ReportDescriptor"),
        _cf.CFDataCreate(kCFAllocatorDefault, descriptor, len(REPORT_DESCRIPTOR)),
    ]
    pairs = [(owned[i], owned[i + 1]) for i in range(0, len(owned), 2)]
    return _cfdict(pairs), owned


def _create_device() -> tuple[int | None, list[int]]:
    properties, owned = _build_properties()
    device = _iokit.IOHIDUserDeviceCreate(kCFAllocatorDefault, properties)
    return device, owned


def entitlement_available() -> bool:
    """True when this process can actually create a virtual HID device."""
    if _cf is None or _iokit is None:
        return False
    device, owned = _create_device()
    if device:
        _cf.CFRelease(device)
    for ref in owned:
        if ref:
            _cf.CFRelease(ref)
    return bool(device)


class MacOSGamepad(VirtualGamepad):
    name = "macos-iohid"

    def __init__(self) -> None:
        super().__init__()
        self._thread: threading.Thread | None = None
        self._device: int | None = None
        self._runloop: int | None = None
        self._owned: list[int] = []
        self._ready = threading.Event()
        self._error: str | None = None
        self._available: bool | None = None

    @property
    def available(self) -> bool:
        if self._available is None:
            self._available = entitlement_available()
        return self._available

    @property
    def status(self) -> str:
        if self._thread is not None and self._thread.is_alive() and self._device:
            return f"{PRODUCT} active ({VENDOR_ID:04X}:{PRODUCT_ID:04X})"
        if self.available:
            return "Virtual HID device available, not connected"
        return REASON

    def connect(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return

        self._error = None
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="macrodeck-hid", daemon=True)
        self._thread.start()

        if not self._ready.wait(5.0):
            raise GamepadUnavailable("timed out creating the virtual HID device")
        if self._error:
            raise GamepadUnavailable(self._error)

    def _run(self) -> None:
        device, owned = _create_device()
        self._owned = owned

        if not device:
            self._error = REASON
            self._available = False
            self._ready.set()
            return

        self._device = device
        self._available = True
        runloop = _cf.CFRunLoopGetCurrent()
        self._runloop = runloop

        _iokit.IOHIDUserDeviceScheduleWithRunLoop(device, runloop, _kCFRunLoopDefaultMode)
        self._ready.set()

        _cf.CFRunLoopRun()

        _iokit.IOHIDUserDeviceUnscheduleFromRunLoop(device, runloop, _kCFRunLoopDefaultMode)
        _cf.CFRelease(device)
        for ref in self._owned:
            if ref:
                _cf.CFRelease(ref)
        self._owned = []
        self._device = None

    def disconnect(self) -> None:
        self._pressed.clear()

        if self._runloop:
            _cf.CFRunLoopStop(self._runloop)
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        self._thread = None
        self._runloop = None

    def _write_state(self, pressed: frozenset[int]) -> None:
        if not self._device:
            raise GamepadUnavailable(REASON)

        report = bytearray(REPORT_LENGTH)
        for button_id in pressed:
            bit = button_id - 1
            report[bit // 8] |= 1 << (bit % 8)

        ok = _iokit.IOHIDUserDeviceHandleReport(
            self._device, bytes(report), REPORT_LENGTH
        )
        if not ok:
            raise GamepadUnavailable("IOHIDUserDeviceHandleReport rejected the report")
