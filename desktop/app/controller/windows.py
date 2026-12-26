"""Windows backend via HIDMaestro.

Status: NOT TESTED. No Windows machine was available while this was written, so
nothing here is claimed to work. Every failure path reports why instead of
pretending a controller exists.

Why HIDMaestro: 24 independent buttons cannot be expressed in XInput, which caps
at 14. HIDMaestro is a user-mode (UMDF2) driver, needs no EV code-signing
certificate and no reboot, and its HidDescriptorBuilder.AddButtons(24) declares a
24-button HID gamepad that XInput, DirectInput, SDL3, WGI and the browser Gamepad
API all enumerate. ViGEmBus is retired; vJoy is DirectInput-only and unmaintained.

Requirements on the target machine:
  * HIDMaestro installed (https://hidmaestro.org)
  * pythonnet (pip install pythonnet)
  * the HIDMaestro.Core.dll path, either on sys.path or in MACRODECK_HIDMAESTRO_DLL
"""

from __future__ import annotations

import os

from .base import GamepadUnavailable, VirtualGamepad

DLL_ENV = "MACRODECK_HIDMAESTRO_DLL"
PROFILE_ID = "macrodeck-24btn"

REASON = (
    "Windows backend is not verified: it needs HIDMaestro installed, pythonnet, "
    "and HIDMaestro.Core.dll on the path or in " + DLL_ENV
)

# Where HIDMaestro's managed core usually lands. The installer does not put it on
# the assembly path, so a bare AddReference("HIDMaestro.Core") fails with a
# generic load error that says nothing useful.
DLL_CANDIDATES = (
    r"C:\Program Files\HIDMaestro\HIDMaestro.Core.dll",
    r"C:\Program Files (x86)\HIDMaestro\HIDMaestro.Core.dll",
    r"C:\hidmaestro\pkg\HIDMaestro.Core.dll",
    r"C:\c\hidmaestro\pkg\HIDMaestro.Core.dll",
)


def _find_dll() -> str | None:
    """Return the first HIDMaestro.Core.dll that exists, or None."""
    for candidate in DLL_CANDIDATES:
        if os.path.exists(candidate):
            return candidate

    for root in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if not root:
            continue
        candidate = os.path.join(root, "HIDMaestro", "HIDMaestro.Core.dll")
        if os.path.exists(candidate):
            return candidate

    return None


def _load_core():
    """Import HIDMaestro.Core through pythonnet. Raises GamepadUnavailable."""
    # HIDMaestro.Core targets .NET 8. pythonnet defaults to .NET Framework, which
    # cannot load it: every type fails with a ValueTuple/System.Runtime mismatch.
    # The runtime is chosen when clr is first imported, so set it beforehand.
    os.environ.setdefault("PYTHONNET_RUNTIME", "coreclr")

    try:
        import clr  # type: ignore[import-not-found]
    except ImportError as error:
        raise GamepadUnavailable(
            f"pythonnet is not installed ({error}); run: pip install pythonnet"
        ) from error

    dll = os.environ.get(DLL_ENV)
    if not dll:
        dll = _find_dll()
    if dll:
        if not os.path.exists(dll):
            raise GamepadUnavailable(f"{DLL_ENV} points at a missing file: {dll}")
        clr.AddReference(dll)
    else:
        try:
            clr.AddReference("HIDMaestro.Core")
        except Exception as error:  # noqa: BLE001 - pythonnet raises varied types
            raise GamepadUnavailable(
                f"HIDMaestro.Core could not be loaded ({error}); set {DLL_ENV}"
            ) from error

    try:
        from HIDMaestro import HidDescriptorBuilder, HMProfileBuilder  # type: ignore
    except ImportError as error:
        raise GamepadUnavailable(
            f"HIDMaestro.Core loaded but its builder types were not found ({error})"
        ) from error

    return HidDescriptorBuilder, HMProfileBuilder


def _find_context():
    """Locate the HIDMaestro context type. The SDK names it differently by build."""
    import HIDMaestro as core  # type: ignore[import-not-found]

    for name in ("HIDMaestroContext", "HMContext", "Context", "HIDMaestro"):
        candidate = getattr(core, name, None)
        if candidate is not None and hasattr(candidate, "CreateController"):
            return candidate

    for name in dir(core):
        candidate = getattr(core, name, None)
        if candidate is not None and hasattr(candidate, "CreateController"):
            return candidate

    raise GamepadUnavailable(
        "HIDMaestro.Core exposes no type with CreateController; the SDK version "
        "differs from the one this adapter was written against"
    )


class WindowsGamepad(VirtualGamepad):
    name = "windows-hidmaestro"

    def __init__(self) -> None:
        super().__init__()
        self._controller = None
        self._context = None
        self._probe_error: str | None = None
        self._probed = False

    def _probe(self) -> str | None:
        if self._probed:
            return self._probe_error
        self._probed = True
        try:
            _load_core()
        except GamepadUnavailable as error:
            self._probe_error = str(error)
        return self._probe_error

    @property
    def available(self) -> bool:
        return self._probe() is None

    @property
    def status(self) -> str:
        if self._controller is not None:
            return f"HIDMaestro controller active ({PROFILE_ID})"
        error = self._probe()
        if error:
            return error
        return "HIDMaestro ready, not connected"

    def connect(self) -> None:
        error = self._probe()
        if error:
            raise GamepadUnavailable(error)

        HidDescriptorBuilder, HMProfileBuilder = _load_core()
        context_type = _find_context()

        try:
            self._context = context_type()
            descriptor = (
                HidDescriptorBuilder()
                .Gamepad()
                .AddButtons(24)
                .Build()
            )
            profile = (
                HMProfileBuilder()
                .FromDescriptorBuilder(descriptor)
                .Id(PROFILE_ID)
                .Build()
            )
            self._controller = self._context.CreateController(profile)
        except Exception as error:  # noqa: BLE001 - surface any SDK failure verbatim
            self._controller = None
            raise GamepadUnavailable(f"HIDMaestro refused the controller: {error}") from error

    def disconnect(self) -> None:
        self._pressed.clear()
        controller = self._controller
        self._controller = None
        if controller is not None:
            try:
                controller.Dispose()
            except Exception:  # noqa: BLE001 - disposal must never raise
                pass

    def _write_state(self, pressed: frozenset[int]) -> None:
        if self._controller is None:
            raise GamepadUnavailable(REASON)

        try:
            for button_id in range(1, 25):
                self._controller.SetButton(button_id, button_id in pressed)
        except Exception as error:  # noqa: BLE001 - surface any SDK failure verbatim
            raise GamepadUnavailable(f"HIDMaestro rejected the report: {error}") from error
