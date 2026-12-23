import unittest

from app.controller.base import GamepadUnavailable, VirtualGamepad
from app.controller.manager import ControllerManager
from app.controller.null_backend import NullGamepad


class RecordingGamepad(VirtualGamepad):
    name = "recording"

    def __init__(self):
        super().__init__()
        self.writes = []
        self.connected = False

    @property
    def available(self):
        return True

    @property
    def status(self):
        return "recording"

    def connect(self):
        self.connected = True

    def disconnect(self):
        self.connected = False

    def _write_state(self, pressed):
        self.writes.append(frozenset(pressed))


class UnavailableGamepad(VirtualGamepad):
    name = "unavailable"

    @property
    def available(self):
        return False

    @property
    def status(self):
        return "nope"

    def connect(self):
        raise GamepadUnavailable("nope")

    def disconnect(self):
        pass

    def _write_state(self, pressed):
        raise GamepadUnavailable("nope")


class GamepadStateTests(unittest.TestCase):
    def test_press_and_release_write_full_state(self):
        pad = RecordingGamepad()
        pad.press_button(1)
        pad.press_button(2)
        pad.release_button(1)
        self.assertEqual(pad.writes, [frozenset({1}), frozenset({1, 2}), frozenset({2})])

    def test_duplicate_press_is_idempotent(self):
        pad = RecordingGamepad()
        pad.press_button(3)
        pad.press_button(3)
        self.assertEqual(len(pad.writes), 1)

    def test_release_unpressed_is_noop(self):
        pad = RecordingGamepad()
        pad.release_button(9)
        self.assertEqual(pad.writes, [])

    def test_release_all_clears_everything(self):
        pad = RecordingGamepad()
        for button in (1, 5, 24):
            pad.press_button(button)
        pad.release_all()
        self.assertEqual(pad.pressed, frozenset())
        self.assertEqual(pad.writes[-1], frozenset())

    def test_out_of_range_rejected(self):
        pad = RecordingGamepad()
        with self.assertRaises(ValueError):
            pad.press_button(0)
        with self.assertRaises(ValueError):
            pad.press_button(25)


class ManagerTests(unittest.TestCase):
    def test_unavailable_backend_reports_failure(self):
        manager = ControllerManager(UnavailableGamepad())
        self.assertFalse(manager.connect())
        self.assertFalse(manager.connected)
        self.assertEqual(manager.last_error, "nope")

    def test_buttons_ignored_when_not_connected(self):
        pad = RecordingGamepad()
        manager = ControllerManager(pad)
        manager.handle_button(1, True)
        self.assertEqual(pad.writes, [])

    def test_buttons_forwarded_when_connected(self):
        pad = RecordingGamepad()
        manager = ControllerManager(pad)
        self.assertTrue(manager.connect())
        manager.handle_button(7, True)
        manager.handle_button(7, False)
        self.assertEqual(pad.writes, [frozenset({7}), frozenset()])

    def test_disconnect_releases_all(self):
        pad = RecordingGamepad()
        manager = ControllerManager(pad)
        manager.connect()
        manager.handle_button(2, True)
        manager.disconnect()
        self.assertEqual(pad.pressed, frozenset())
        self.assertFalse(manager.connected)

    def test_null_backend_never_claims_to_be_real(self):
        pad = NullGamepad("test")
        self.assertFalse(pad.is_real)
        self.assertIn("test", pad.status)


if __name__ == "__main__":
    unittest.main()
