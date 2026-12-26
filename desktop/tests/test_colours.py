"""Tests for the shared colour maths."""

import unittest

from app.colours import (
    DARK_TEXT,
    LIGHT_TEXT,
    contrast_ratio,
    hover_border,
    is_bright,
    mix,
    parse,
    readable_text_colour,
    relative_luminance,
)
from app.config.model import Button


class ParseTests(unittest.TestCase):
    def test_accepts_hash_and_bare_hex(self):
        self.assertEqual(parse("#FF8000"), (255, 128, 0))
        self.assertEqual(parse("FF8000"), (255, 128, 0))

    def test_expands_three_digit_shorthand(self):
        self.assertEqual(parse("#F80"), (255, 136, 0))

    def test_rejects_malformed(self):
        for value in ("", "#", "#GGGGGG", "12345", None, 42):
            self.assertIsNone(parse(value), value)


class LuminanceTests(unittest.TestCase):
    def test_black_and_white_are_the_extremes(self):
        self.assertAlmostEqual(relative_luminance("#000000"), 0.0, places=6)
        self.assertAlmostEqual(relative_luminance("#FFFFFF"), 1.0, places=6)

    def test_uses_wcag_weights_not_luma(self):
        # WCAG weights green far above red; luma weighting would put these
        # closer together. Pure green must be much brighter than pure red.
        self.assertGreater(relative_luminance("#00FF00"), relative_luminance("#FF0000") * 3)

    def test_malformed_colour_is_treated_as_black(self):
        self.assertEqual(relative_luminance("nonsense"), 0.0)


class ContrastTests(unittest.TestCase):
    def test_black_on_white_is_the_maximum(self):
        self.assertAlmostEqual(contrast_ratio("#000000", "#FFFFFF"), 21.0, places=4)

    def test_identical_colours_have_no_contrast(self):
        self.assertAlmostEqual(contrast_ratio("#315A86", "#315A86"), 1.0, places=6)

    def test_ratio_is_symmetric(self):
        self.assertAlmostEqual(
            contrast_ratio("#123456", "#ABCDEF"),
            contrast_ratio("#ABCDEF", "#123456"),
            places=6,
        )


class ReadableTextTests(unittest.TestCase):
    def test_dark_text_on_bright_backgrounds(self):
        for background in ("#FFFFFF", "#FFD400", "#7CFC00", "#C0C0C0"):
            self.assertEqual(readable_text_colour(background), DARK_TEXT, background)

    def test_light_text_on_dark_backgrounds(self):
        for background in ("#000000", "#101319", "#315A86", "#1B3A2F"):
            self.assertEqual(readable_text_colour(background), LIGHT_TEXT, background)

    def test_chosen_colour_always_meets_the_other_option(self):
        # The whole point: never pick the worse of the two.
        for red in range(0, 256, 17):
            for green in range(0, 256, 51):
                for blue in range(0, 256, 51):
                    background = "#{:02X}{:02X}{:02X}".format(red, green, blue)
                    chosen = readable_text_colour(background)
                    other = LIGHT_TEXT if chosen == DARK_TEXT else DARK_TEXT
                    self.assertGreaterEqual(
                        contrast_ratio(background, chosen),
                        contrast_ratio(background, other),
                        background,
                    )

    def test_malformed_background_falls_back_to_light(self):
        self.assertEqual(readable_text_colour("not-a-colour"), LIGHT_TEXT)


class MixTests(unittest.TestCase):
    def test_endpoints_are_the_inputs(self):
        self.assertEqual(mix("#000000", "#FFFFFF", 0.0), "#000000")
        self.assertEqual(mix("#000000", "#FFFFFF", 1.0), "#FFFFFF")

    def test_midpoint_is_grey(self):
        self.assertEqual(mix("#000000", "#FFFFFF", 0.5), "#808080")

    def test_amount_is_clamped(self):
        self.assertEqual(mix("#000000", "#FFFFFF", -1.0), "#000000")
        self.assertEqual(mix("#000000", "#FFFFFF", 5.0), "#FFFFFF")


class HoverBorderTests(unittest.TestCase):
    def test_light_button_gets_a_darker_edge(self):
        border = hover_border("#FFFFFF")
        self.assertLess(relative_luminance(border), relative_luminance("#FFFFFF"))

    def test_dark_button_gets_a_lighter_edge(self):
        border = hover_border("#101319")
        self.assertGreater(relative_luminance(border), relative_luminance("#101319"))

    def test_border_is_visible_against_the_button(self):
        for background in ("#FFFFFF", "#000000", "#315A86", "#FFD400"):
            self.assertGreater(
                contrast_ratio(background, hover_border(background)),
                1.5,
                background,
            )


class IsBrightTests(unittest.TestCase):
    def test_threshold(self):
        self.assertTrue(is_bright("#FFFFFF"))
        self.assertFalse(is_bright("#000000"))


class ButtonLabelColourTests(unittest.TestCase):
    """The model must agree with the shared helper, not keep its own copy."""

    def test_auto_label_colour_matches_the_helper(self):
        for colour in ("#FFFFFF", "#000000", "#FFD400", "#315A86"):
            button = Button(1, "Test", colour)
            self.assertEqual(button.label_colour, readable_text_colour(colour), colour)

    def test_explicit_text_colour_wins(self):
        button = Button(1, "Test", "#FFFFFF", text_colour="#123456")
        self.assertEqual(button.label_colour, "#123456")


if __name__ == "__main__":
    unittest.main()
