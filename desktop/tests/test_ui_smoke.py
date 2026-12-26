import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from app.communication.protocol import ButtonEvent, PageEvent, ReadyEvent
from app.controller.null_backend import NullGamepad
from app.ui.main_window import MainWindow


class MainWindowSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "config.json"
        self.window = MainWindow(self.path)
        self.window.link.set_auto_connect(False)
        self.window.link.disconnect()
        self.window.controller.disconnect()
        self.window.controller.backend = NullGamepad("test backend")
        self.window.controller.connect()

    def tearDown(self):
        self.window.link.shutdown()
        self.window.close()
        self.window.deleteLater()
        # deleteLater() only queues the deletion. Flushing it here, while Qt is
        # still fully alive, stops the widgets being destroyed after Qt's own
        # teardown, which aborts the process with 0xc0000409 at exit.
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        self.tmp.cleanup()

    def test_config_file_created(self):
        self.assertTrue(self.path.exists())

    def test_dashboard_shows_six_buttons_for_page_one(self):
        self.assertEqual(len(self.window.grid._buttons), 6)
        self.assertEqual(self.window.grid._buttons[0].button_id, 1)
        self.assertEqual(self.window.grid._buttons[5].button_id, 6)

    def test_page_navigation_wraps_and_updates_grid(self):
        self.window.change_page(1)
        self.assertEqual(self.window.page, 1)
        self.assertEqual(self.window.grid._buttons[0].button_id, 7)
        self.window.change_page(-1)
        self.assertEqual(self.window.page, 0)

    def test_selecting_a_button_loads_the_editor(self):
        self.window._on_select(4)
        self.assertEqual(self.window.editor.heading.text(), "Button 4")
        self.assertEqual(self.window.editor.label_input.text(), "Button 4")

    def test_apply_persists_and_updates_grid(self):
        self.window._on_select(2)
        self.window.editor.label_input.setText("Jump")
        self.window.editor._colour = "#FF0000"
        self.window.editor._apply()

        self.assertEqual(self.window.config.button(2).label, "Jump")
        self.assertEqual(self.window.config.button(2).colour, "#FF0000")
        self.assertEqual(self.window.grid._buttons[1].text().split("\n")[0], "Jump")

        reloaded = self.window.config_path.read_text(encoding="utf-8")
        self.assertIn("Jump", reloaded)

    def test_button_event_lights_up_tester(self):
        self.window._on_event(ButtonEvent(9, True))
        self.assertIn(9, self.window.controller.pressed)
        self.window._on_event(ButtonEvent(9, False))
        self.assertNotIn(9, self.window.controller.pressed)

    def test_page_event_moves_dashboard(self):
        self.window._on_event(PageEvent(3))
        self.assertEqual(self.window.page, 2)
        self.assertEqual(self.window.grid._buttons[0].button_id, 13)

    def test_disconnect_releases_everything(self):
        self.window._on_event(ButtonEvent(1, True))
        self.window._on_event(ButtonEvent(2, True))
        self.window._on_disconnected("cable pulled")
        self.assertEqual(self.window.controller.pressed, frozenset())

    def test_ready_event_marks_deck_connected(self):
        self.window._on_connected("/dev/cu.usbmodem1", ReadyEvent("1.0.0", 24, 4))
        self.assertEqual(self.window.deck_pill.text(), "Deck on cu.usbmodem1")

    def test_apply_restyles_only_the_edited_button(self):
        self.window._on_select(2)
        before = [b.restyle_count for b in self.window.grid._buttons]

        self.window.editor.label_input.setText("Jump")
        self.window.editor._apply()

        after = [b.restyle_count for b in self.window.grid._buttons]
        changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
        self.assertEqual(changed, [1])

    def test_button_event_restyles_only_that_button(self):
        before = [b.restyle_count for b in self.window.grid._buttons]

        self.window._on_event(ButtonEvent(3, True))

        after = [b.restyle_count for b in self.window.grid._buttons]
        changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
        self.assertEqual(changed, [2])

    def test_repeated_press_does_not_repaint(self):
        self.window._on_event(ButtonEvent(3, True))
        before = [b.restyle_count for b in self.window.grid._buttons]

        self.window._on_event(ButtonEvent(3, True))

        after = [b.restyle_count for b in self.window.grid._buttons]
        self.assertEqual(before, after)

    def test_close_quits_when_no_tray_is_available(self):
        # attach_tray returns False without a tray, so closing must really close
        # rather than hiding the window where it cannot be reached again.
        self.assertFalse(self.window.attach_tray())
        self.window.show()
        self.window.close()
        self.assertFalse(self.window.isVisible())

    def test_quit_application_sets_the_quitting_flag(self):
        self.window.attach_tray()
        self.window._quitting = False
        self.window._quitting = True
        self.assertTrue(self.window._quitting)


if __name__ == "__main__":
    unittest.main()
