"""Version numbers for MacroDeck.

`VERSION` at the repository root is the single source of truth for the app
version. The packaging spec, the Inno Setup script and the build scripts all
read that file, so the installer can never claim a version the app does not
report.

`FIRMWARE_VERSION` mirrors `FIRMWARE_VERSION` in arduino/MacroDeckR4. A test
asserts the two match, so a firmware bump that forgets the app fails the suite.
"""

from __future__ import annotations

from pathlib import Path

FIRMWARE_VERSION = "2.1.0-r4"

# Used only when the file is absent, which happens inside a frozen bundle where
# the repository layout no longer exists.
_FALLBACK = "0.1.0"


def _read_version() -> str:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "VERSION"
        if candidate.is_file():
            try:
                text = candidate.read_text(encoding="utf-8").strip()
            except OSError:
                break
            if text:
                return text
    return _FALLBACK


APP_VERSION = _read_version()
