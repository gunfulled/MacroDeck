import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.audio.volume import VolumeTarget
from app.config.model import Button
from app.ui.volume_dialog import VolumeDialog, VolumeSlider


class FakeController:
    """Per-target levels; None means the target cannot report a level."""

    def __init__(self, levels):
        self.levels = dict(levels)
        self.calls = []

    def targets(self):
        return [VolumeTarget(t, t, t.split(":")[0]) for t in self.levels]

    def get(self, target):
        return self.levels.get(target)

    def set(self, target, value):
        self.calls.append((target, value))
        self.levels[target] = value
        return True


class VolumeSliderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.slider = VolumeSlider()
        self.slider.resize(320, 64)

    def test_value_at_maps_edges_and_centre(self):
        self.assertEqual(self.slider._value_at(0), 0)
        self.assertEqual(self.slider._value_at(12), 0)
        self.assertEqual(self.slider._value_at(160), 50)
        self.assertEqual(self.slider._value_at(308), 100)
        self.assertEqual(self.slider._value_at(999), 100)

    def test_set_value_clamps_and_emits_only_on_change(self):
        seen = []
        self.slider.valueChanged.connect(seen.append)

        self.slider.set_value(150, notify=True)
        self.assertEqual(self.slider.value(), 100)

        self.slider.set_value(-5, notify=True)
        self.assertEqual(self.slider.value(), 0)

        self.slider.set_value(0, notify=True)
        self.assertEqual(seen, [100, 0], "an unchanged value must not emit")


class VolumeDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _dialog(self, levels):
        button = Button(id=0, label="Volume", colour="#315A86")
        controller = FakeController(levels)
        return VolumeDialog(button, controller), controller

    def test_loads_the_stored_level(self):
        dialog, _ = self._dialog({"master": 42})
        self.assertEqual(dialog.slider.value(), 42)

    def test_switching_target_loads_that_targets_level(self):
        dialog, _ = self._dialog({"master": 42, "output:Speakers": 88})
        dialog.target_box.setCurrentIndex(1)
        self.assertEqual(dialog._current_target(), "output:Speakers")
        self.assertEqual(dialog.slider.value(), 88)

    def test_warning_clears_when_a_reporting_target_is_selected(self):
        dialog, _ = self._dialog({"master": 42, "app:Discord.exe": None})

        dialog.target_box.setCurrentIndex(1)
        self.assertIn("does not report", dialog.note.text())

        dialog.target_box.setCurrentIndex(0)
        self.assertEqual(dialog.note.text(), "", "stale warning must clear")

    def test_no_targets_disables_the_slider(self):
        dialog, _ = self._dialog({})
        self.assertFalse(dialog.slider.isEnabled())
        self.assertFalse(dialog.target_box.isEnabled())

    def test_dragging_applies_to_the_selected_target(self):
        dialog, controller = self._dialog({"master": 42, "output:Speakers": 88})
        dialog.target_box.setCurrentIndex(1)
        dialog.slider.set_value(60, notify=True)
        self.assertEqual(controller.calls, [("output:Speakers", 60)])


if __name__ == "__main__":
    unittest.main()
