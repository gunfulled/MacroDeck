import subprocess
import sys
import unittest
from pathlib import Path

from app.controller.base import GamepadUnavailable
from app.controller.macos import (
    ENTITLEMENT,
    REPORT_DESCRIPTOR,
    REPORT_LENGTH,
    MacOSGamepad,
    entitlement_available,
)


class MacOSImportTests(unittest.TestCase):
    """The module must import on every platform, not just macOS.

    manager.py probes it unconditionally, so a binding evaluated at import time
    outside the framework guard makes the whole app unimportable on Windows.
    """

    def test_imports_when_frameworks_are_missing(self):
        root = Path(__file__).resolve().parent.parent
        script = (
            "import sys\n"
            f"sys.path.insert(0, {str(root)!r})\n"
            "import ctypes.util\n"
            "ctypes.util.find_library = lambda name: None\n"
            "import app.controller.macos as m\n"
            "assert m._cf is None and m._iokit is None\n"
            "assert m.entitlement_available() is False\n"
            "assert m.REPORT_LENGTH == 4\n"
            "print('ok')\n"
        )
        # The path is injected in the script rather than through cwd or
        # PYTHONPATH: an embedded interpreter with a ._pth file honours neither.
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=root,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ok", result.stdout)


@unittest.skipUnless(sys.platform == "darwin", "macOS only")
class MacOSBackendTests(unittest.TestCase):
    def test_descriptor_declares_24_buttons(self):
        self.assertIn(bytes([0x29, 0x18]), REPORT_DESCRIPTOR)
        self.assertIn(bytes([0x95, 0x18]), REPORT_DESCRIPTOR)
        self.assertEqual(REPORT_LENGTH, 4)

    def test_backend_reports_availability_truthfully(self):
        pad = MacOSGamepad()
        self.assertEqual(pad.available, entitlement_available())

    def test_connect_either_works_or_explains_the_entitlement(self):
        pad = MacOSGamepad()
        try:
            pad.connect()
        except GamepadUnavailable as error:
            self.assertIn(ENTITLEMENT, str(error))
            self.assertFalse(pad.available)
        else:
            self.assertTrue(pad.available)
            pad.disconnect()

    def test_status_is_never_empty(self):
        self.assertTrue(MacOSGamepad().status.strip())

    def test_write_without_device_raises(self):
        pad = MacOSGamepad()
        with self.assertRaises(GamepadUnavailable):
            pad._write_state(frozenset({1}))


if __name__ == "__main__":
    unittest.main()
