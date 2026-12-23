import json
import tempfile
import unittest
from pathlib import Path

from app.config.model import (
    ACTION_CONTROLLER,
    ACTION_VOLUME,
    BUTTON_COUNT,
    BUTTONS_PER_PAGE,
    ICON_MAX,
    MAX_PAGES,
    VOLUME_MASTER,
    Button,
    DeckConfig,
    default_config,
    icon_code,
    load_config,
    sanitise_colour,
    sanitise_icon,
    sanitise_label,
    save_config,
)


class SanitiseTests(unittest.TestCase):
    def test_label_strips_pipe_and_control_chars(self):
        self.assertEqual(sanitise_label("A|B\x00C"), "A/BC")

    def test_label_truncated_to_twelve(self):
        self.assertEqual(len(sanitise_label("x" * 50)), 12)

    def test_empty_label_falls_back(self):
        self.assertEqual(sanitise_label("   ", "Button 3"), "Button 3")

    def test_colour_normalised(self):
        self.assertEqual(sanitise_colour("#ff0000"), "#FF0000")
        self.assertEqual(sanitise_colour("00ff00"), "#00FF00")

    def test_bad_colour_falls_back(self):
        self.assertEqual(sanitise_colour("nope"), "#315A86")
        self.assertEqual(sanitise_colour(None), "#315A86")


class VolumeButtonTests(unittest.TestCase):
    def test_old_config_without_new_fields_still_loads(self):
        data = {
            "device": "MacroDeck",
            "version": 1,
            "buttons": [
                {"id": i, "label": f"B{i}", "colour": "#112233"}
                for i in range(1, BUTTON_COUNT + 1)
            ],
        }
        config, warnings = DeckConfig.from_dict(data)
        self.assertEqual(warnings, [])
        button = config.button(1)
        self.assertEqual(button.action, ACTION_CONTROLLER)
        self.assertEqual(button.icon, "")
        self.assertEqual(button.volume_target, VOLUME_MASTER)
        self.assertEqual(button.fill_colour, "")

    def test_volume_button_round_trips(self):
        config = default_config()
        saved = config.set_button(
            5, "Mic", "#204060", "\U0001F3A4", ACTION_VOLUME, "input:Mic", "#FF8800"
        )
        self.assertEqual(saved.action, ACTION_VOLUME)
        self.assertEqual(saved.icon, "\U0001F3A4")
        self.assertEqual(saved.volume_target, "input:Mic")
        self.assertEqual(saved.fill_colour, "#FF8800")

        restored, _ = DeckConfig.from_dict(config.to_dict())
        self.assertEqual(restored.button(5), saved)

    def test_slider_colour_falls_back_to_button_colour(self):
        button = Button(1, "Vol", "#315A86", action=ACTION_VOLUME)
        self.assertEqual(button.slider_colour, "#315A86")
        button.fill_colour = "#AA0000"
        self.assertEqual(button.slider_colour, "#AA0000")

    def test_bad_action_and_target_fall_back(self):
        button = Button(1, "X", action="nope", volume_target="nope").normalised()
        self.assertEqual(button.action, ACTION_CONTROLLER)
        self.assertEqual(button.volume_target, VOLUME_MASTER)

    def test_icon_code_maps_known_emoji(self):
        self.assertEqual(icon_code("\U0001F3A4"), 2)
        self.assertEqual(icon_code("\U0001F50A"), 1)
        self.assertEqual(icon_code("abc"), 0)
        self.assertEqual(icon_code(""), 0)

    def test_icon_strips_pipe_and_control_chars(self):
        self.assertEqual(sanitise_icon("A|B\x00"), "AB")
        self.assertEqual(len(sanitise_icon("x" * 20)), ICON_MAX)


class ConfigTests(unittest.TestCase):
    def test_default_has_24_buttons(self):
        config = default_config()
        self.assertEqual(len(config.buttons), BUTTON_COUNT)
        self.assertEqual([b.id for b in config.buttons], list(range(1, 25)))

    def test_pages_split_six_per_page(self):
        config = default_config()
        self.assertEqual([b.id for b in config.page_buttons(0)], [1, 2, 3, 4, 5, 6])
        self.assertEqual([b.id for b in config.page_buttons(3)], [19, 20, 21, 22, 23, 24])

    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            config = default_config()
            config.set_button(5, "Jump", "#123456")
            save_config(path, config)

            loaded, warnings = load_config(path)
            self.assertEqual(warnings, [])
            self.assertEqual(loaded.button(5).label, "Jump")
            self.assertEqual(loaded.button(5).colour, "#123456")

    def test_missing_file_creates_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "config.json"
            config, warnings = load_config(path)
            self.assertTrue(path.exists())
            self.assertEqual(len(config.buttons), BUTTON_COUNT)
            self.assertTrue(warnings)

    def test_corrupt_file_is_backed_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text("{not json", encoding="utf-8")

            config, warnings = load_config(path)
            self.assertEqual(len(config.buttons), BUTTON_COUNT)
            self.assertTrue(any("backup" in w for w in warnings))
            self.assertEqual(len(list(Path(tmp).glob("config.corrupt-*.json"))), 1)

    def test_missing_buttons_are_filled(self):
        data = {
            "device": "MacroDeck",
            "version": 1,
            "pages": 4,
            "buttons_per_page": 6,
            "buttons": [{"id": 1, "label": "One", "colour": "#FF0000"}],
        }
        config, warnings = DeckConfig.from_dict(data)
        self.assertEqual(len(config.buttons), BUTTONS_PER_PAGE)
        self.assertEqual(config.button(1).label, "One")
        self.assertEqual(config.button(2).label, "Button 2")
        self.assertTrue(any("missing" in w for w in warnings))

    def test_duplicate_and_out_of_range_ids(self):
        data = {
            "buttons": [
                {"id": 1, "label": "A", "colour": "#FF0000"},
                {"id": 1, "label": "B", "colour": "#00FF00"},
                {"id": 999, "label": "C", "colour": "#0000FF"},
            ]
        }
        config, warnings = DeckConfig.from_dict(data)
        self.assertEqual(config.button(1).label, "A")
        self.assertTrue(any("duplicate" in w for w in warnings))
        self.assertTrue(any("out of range" in w for w in warnings))

    def test_non_object_root_rejected(self):
        with self.assertRaises(ValueError):
            DeckConfig.from_dict([1, 2, 3])

    def test_add_page_appends_six_buttons(self):
        config = default_config()
        self.assertEqual(config.pages, 4)
        self.assertEqual(len(config.buttons), 24)

        pages = config.add_page()

        self.assertEqual(pages, 5)
        self.assertEqual(len(config.buttons), 30)
        self.assertEqual(config.button(25).label, "Button 25")
        self.assertEqual(config.page_buttons(4)[0].id, 25)

    def test_add_page_stops_at_limit(self):
        config = default_config()
        while config.pages < MAX_PAGES:
            config.add_page()

        with self.assertRaises(ValueError):
            config.add_page()

    def test_remove_page_renumbers(self):
        config = default_config()
        config.add_page()
        config.set_button(25, "Last", "#FF0000")

        self.assertTrue(config.remove_page(0))

        self.assertEqual(config.pages, 4)
        self.assertEqual(len(config.buttons), 24)
        self.assertEqual(config.button(1).label, "Button 7")
        self.assertEqual(config.button(19).label, "Last")

    def test_remove_last_remaining_page_refused(self):
        config = DeckConfig(buttons=[Button(1, "Only", "#FF0000")])
        self.assertEqual(config.pages, 1)
        self.assertFalse(config.remove_page(0))
        self.assertEqual(config.pages, 1)

    def test_remove_out_of_range_page_refused(self):
        config = default_config()
        self.assertFalse(config.remove_page(9))
        self.assertEqual(config.pages, 4)

    def test_saved_file_matches_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            save_config(path, default_config())
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["device"], "MacroDeck")
            self.assertEqual(data["pages"], 4)
            self.assertEqual(data["buttons_per_page"], 6)
            self.assertEqual(len(data["buttons"]), 24)
            self.assertEqual(
            set(data["buttons"][0]),
            {"id", "label", "colour", "icon", "action", "volume_target", "fill_colour", "text_colour"},
        )


if __name__ == "__main__":
    unittest.main()
