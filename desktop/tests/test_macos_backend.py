import sys
import unittest

from app.controller.base import GamepadUnavailable
from app.controller.macos import (
    ENTITLEMENT,
    REPORT_DESCRIPTOR,
    REPORT_LENGTH,
    MacOSGamepad,
    entitlement_available,
)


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
