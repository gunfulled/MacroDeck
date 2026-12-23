"""Version consistency across the app, the firmware and the packaging files."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from app.version import APP_VERSION, FIRMWARE_VERSION

ROOT = Path(__file__).resolve().parents[2]
DESKTOP = ROOT / "desktop"


class VersionTests(unittest.TestCase):
    def test_version_file_matches_module(self) -> None:
        text = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(text, APP_VERSION)

    def test_version_is_semver(self) -> None:
        self.assertRegex(APP_VERSION, r"^\d+\.\d+\.\d+$")

    def test_firmware_define_matches_module(self) -> None:
        sketch = (ROOT / "arduino" / "MacroDeckR4" / "MacroDeckR4.ino").read_text(
            encoding="utf-8", errors="replace"
        )
        match = re.search(r'#define FIRMWARE_VERSION "([^"]+)"', sketch)
        self.assertIsNotNone(match, "FIRMWARE_VERSION not found in the sketch")
        self.assertEqual(match.group(1), FIRMWARE_VERSION)

    def test_installer_version_is_overridable(self) -> None:
        iss = (DESKTOP / "packaging" / "installer.iss").read_text(encoding="utf-8")
        self.assertIn("#ifndef AppVersion", iss)
        self.assertIn("#define AppVersion", iss)

    def test_spec_reads_version_file(self) -> None:
        spec = (DESKTOP / "packaging" / "MacroDeck.spec").read_text(encoding="utf-8")
        self.assertIn('"VERSION"', spec)
        self.assertIn("APP_VERSION", spec)
        self.assertNotIn('"CFBundleShortVersionString": "0.1.0"', spec)

    def test_requirements_are_pinned(self) -> None:
        for name in ("requirements.txt", "requirements-dev.txt"):
            text = (DESKTOP / name).read_text(encoding="utf-8")
            for line in text.splitlines():
                line = line.strip()
                if not line or line.startswith("#") or line.startswith("-r "):
                    continue
                self.assertIn(
                    "==", line, f"{name}: {line!r} is not pinned to an exact version"
                )


if __name__ == "__main__":
    unittest.main()
