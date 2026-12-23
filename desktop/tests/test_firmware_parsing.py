"""Guards on the firmware command parser.

The fader once failed to open because `SET|6|Volume|315A86||0||1` was split with
`strtok`, which collapses consecutive delimiters. The empty icon field shifted
every later field, so the action parsed as NULL and the button stayed action 0.
These tests fail if that class of bug returns.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

SKETCH = (
    Path(__file__).resolve().parents[2]
    / "arduino"
    / "MacroDeckR4"
    / "MacroDeckR4.ino"
)


class FirmwareParserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = SKETCH.read_text(encoding="utf-8", errors="replace")

    def test_sketch_exists(self) -> None:
        self.assertTrue(SKETCH.is_file())

    def test_set_uses_field_preserving_splitter(self) -> None:
        self.assertIn("splitFields(", self.source)
        set_block = self.source[self.source.index('strncmp(line, "SET|"') :][:600]
        self.assertIn("splitFields(", set_block)
        self.assertNotIn("strtok(", set_block)

    def test_no_strtok_anywhere(self) -> None:
        calls = re.findall(r"\bstrtok\s*\(", self.source)
        self.assertEqual(calls, [], "strtok collapses empty fields; use splitFields")

    def test_splitter_is_bounded(self) -> None:
        block = self.source[self.source.index("uint8_t splitFields(") :][:900]
        self.assertIn("maxFields", block)
        self.assertIn("count < maxFields", block)

    def test_serial_buffer_is_bounded(self) -> None:
        match = re.search(r"#define SERIAL_BUFFER_SIZE (\d+)", self.source)
        self.assertIsNotNone(match)
        self.assertLessEqual(int(match.group(1)), 128)

    def test_overflow_discards_whole_line(self) -> None:
        self.assertIn("serialOverflow", self.source)
        self.assertIn("ERR|OVERFLOW", self.source)

    def test_every_documented_command_has_a_handler(self) -> None:
        for command in (
            "PAGE|",
            "SET|",
            "SYNC",
            "PAGES|",
            "INFO",
            "ACT?",
            "HID?",
            "HIDTEST|",
            "CAL?",
            "VOL?",
        ):
            self.assertIn(
                f'"{command}"', self.source, f"no handler for {command}"
            )

    def test_hid_report_is_four_bytes(self) -> None:
        block = self.source[self.source.index("void sendHidReport()") :][:400]
        self.assertIn("uint8_t report[4]", block)
        self.assertIn("HID().SendReport(0, report, sizeof(report))", block)

    def test_hid_button_count_matches_descriptor(self) -> None:
        self.assertIn("#define HID_BUTTON_COUNT 24", self.source)
        self.assertIn("0x29, 0x18", self.source, "Usage Maximum must be 24")


if __name__ == "__main__":
    unittest.main()
