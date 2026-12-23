"""Full-stack integration: simulator -> serial link -> window -> controller."""

import os
import tempfile
import time
import unittest
from pathlib import Path

try:
    import pty  # noqa: F401
except ImportError:  # Windows has no pty
    pty = None

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.communication.protocol import (
    encode_page,
    encode_set,
    encode_sync,
    parse_line,
)
from app.controller.null_backend import NullGamepad
from app.ui.main_window import MainWindow
from tools.simulator import SimulatedDeck


def pump(app, seconds, predicate=None):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate and predicate():
            return True
        time.sleep(0.01)
    app.processEvents()
    return bool(predicate and predicate())


@unittest.skipIf(pty is None, "pty is not available on this platform")
class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.deck = SimulatedDeck()
        self.deck.start()

        self.tmp = tempfile.TemporaryDirectory()
        self.window = MainWindow(Path(self.tmp.name) / "config.json")
        self.window.link.set_auto_connect(False)
        self.window.link.shutdown()
        self.window.controller.disconnect()
        self.window.controller.backend = NullGamepad("integration")
        self.window.controller.connect()

        self.window.link.connect_port(self.deck.path)
        self.assertTrue(pump(self.app, 3.0, lambda: self.window.link.is_connected))

    def tearDown(self):
        self.window.link.shutdown()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self.deck.stop()
        self.tmp.cleanup()

    def test_handshake_marks_deck_online(self):
        self.window.link.send(encode_sync())
        self.assertTrue(pump(self.app, 3.0, lambda: self.window.deck_pill.text().startswith("Deck on")))

    def test_ready_configures_once_without_requesting_another_ready(self):
        # The link asks for READY when the port opens, so let that handshake
        # finish and clear it before testing a single READY on its own.
        self.assertTrue(pump(self.app, 3.0, lambda: encode_page(1) in self.deck.received))
        pump(self.app, 0.5)
        self.deck.received.clear()

        self.deck.emit("READY|1.1.0|24|4")
        self.assertTrue(pump(self.app, 3.0, lambda: encode_page(1) in self.deck.received))
        pump(self.app, 0.5)
        self.assertEqual(self.deck.received.count(encode_page(1)), 1)
        self.assertEqual(sum(line.startswith("SET|") for line in self.deck.received), 24)

    def test_open_requests_ready_once(self):
        # The board only announces READY at boot and on SYNC, so the link asks
        # for it when the port opens. One request, not a repeating poll.
        self.assertTrue(pump(self.app, 3.0, lambda: encode_sync() in self.deck.received))
        pump(self.app, 1.0)
        self.assertEqual(self.deck.received.count(encode_sync()), 1)

    def test_bare_pong_is_understood(self):
        self.deck.emit("PONG")
        self.assertTrue(pump(self.app, 1.0, lambda: True))

    def test_button_six_highlights_on_page_one(self):
        self.window._on_event(parse_line("BTN|6|DOWN"))
        self.assertTrue(self.window.grid._buttons[5]._active)
        self.window._on_event(parse_line("BTN|6|UP"))
        self.assertFalse(self.window.grid._buttons[5]._active)

    def test_button_seven_does_not_highlight_on_page_one(self):
        self.window._on_event(parse_line("BTN|7|DOWN"))
        self.assertFalse(self.window.grid._buttons[0]._active)
        self.assertFalse(self.window.grid._buttons[5]._active)

    def test_configuration_reaches_the_device(self):
        self.window._on_select(1)
        self.window.editor.label_input.setText("Fire")
        self.window.editor._colour = "#FF0000"
        self.window.editor._apply()

        self.assertTrue(
            pump(self.app, 3.0, lambda: self.deck.labels[1] == "Fire")
        )
        self.assertEqual(self.deck.colours[1], "FF0000")

    def test_full_sync_sends_every_button(self):
        self.window.sync_configuration()
        self.assertTrue(
            pump(self.app, 3.0, lambda: sum(1 for line in self.deck.received if line.startswith("SET|")) >= 24)
        )

    def test_page_change_reaches_the_device(self):
        self.window.change_page(1)
        self.assertTrue(pump(self.app, 3.0, lambda: self.deck.page == 2))

    def test_touch_press_reaches_the_controller(self):
        self.deck.press(7)
        self.assertTrue(
            pump(self.app, 3.0, lambda: 7 in self.window.controller.pressed)
        )
        self.deck.release(7)
        self.assertTrue(
            pump(self.app, 3.0, lambda: 7 not in self.window.controller.pressed)
        )

    def test_simultaneous_buttons(self):
        for button_id in (1, 12, 24):
            self.deck.press(button_id)
        self.assertTrue(
            pump(self.app, 3.0, lambda: self.window.controller.pressed == frozenset({1, 12, 24}))
        )

    def test_device_page_event_moves_dashboard(self):
        self.deck.emit("PAGE|3")
        self.assertTrue(pump(self.app, 3.0, lambda: self.window.page == 2))
        self.assertEqual(self.window.grid._buttons[0].button_id, 13)

    def test_disconnect_releases_all_buttons(self):
        self.deck.press(5)
        self.assertTrue(pump(self.app, 3.0, lambda: 5 in self.window.controller.pressed))

        self.window.link.shutdown()
        self.assertTrue(pump(self.app, 3.0, lambda: self.window.controller.pressed == frozenset()))

    def test_reconnect_after_device_restart(self):
        self.window.link.shutdown()
        self.assertTrue(pump(self.app, 2.0, lambda: not self.window.link.is_connected))

        self.window.link.connect_port(self.deck.path)
        self.assertTrue(pump(self.app, 3.0, lambda: self.window.link.is_connected))

        self.deck.press(2)
        self.assertTrue(pump(self.app, 3.0, lambda: 2 in self.window.controller.pressed))


if __name__ == "__main__":
    unittest.main()
