"""Configuration model, validation and persistence for MacroDeck."""

from __future__ import annotations

import json
import os
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

BUTTON_COUNT = 24
BUTTONS_PER_PAGE = 6
PAGE_COUNT = 4

# The panel stores up to MAX_PAGES pages in its data flash. The desktop app may
# hold more than that, but only this many can be pushed to the device.
MAX_PAGES = 48
MAX_BUTTONS = MAX_PAGES * BUTTONS_PER_PAGE
LABEL_MAX = 12
ICON_MAX = 4
DEFAULT_COLOUR = "#315A86"
CONFIG_VERSION = 2

ACTION_CONTROLLER = "controller"
ACTION_VOLUME = "volume"
ACTIONS = (ACTION_CONTROLLER, ACTION_VOLUME)

VOLUME_MASTER = "master"
VOLUME_OUTPUT = "output"
VOLUME_INPUT = "input"

COLOUR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

# Emoji the LCD can draw as a vector glyph, mapped to the firmware icon code.
ICON_CODES = {
    "\U0001F50A": 1,  # speaker high volume
    "\U0001F509": 1,  # speaker medium volume
    "\U0001F508": 1,  # speaker low volume
    "\U0001F507": 1,  # muted speaker
    "\U0001F3A4": 2,  # microphone
    "\U0001F3A7": 3,  # headphones
    "\U0001F3B5": 4,  # musical note
    "\U0001F3AE": 5,  # video game
    "\u23F8": 6,      # pause
    "\u25B6": 7,      # play
}


def icon_code(icon: str) -> int:
    """Firmware glyph code for an emoji, or 0 when the LCD cannot draw it."""
    for char in icon or "":
        if char in ICON_CODES:
            return ICON_CODES[char]
    return 0


def sanitise_icon(value: str) -> str:
    """Keep emoji for the app, strip anything that would break the protocol."""
    if not isinstance(value, str):
        return ""
    text = _CONTROL_RE.sub("", value)
    text = text.replace("|", "").strip()
    return text[:ICON_MAX]


def sanitise_action(value: str) -> str:
    if isinstance(value, str) and value.strip().lower() in ACTIONS:
        return value.strip().lower()
    return ACTION_CONTROLLER


def sanitise_volume_target(value: str) -> str:
    if not isinstance(value, str):
        return VOLUME_MASTER
    candidate = value.strip()
    if candidate in (VOLUME_MASTER, VOLUME_OUTPUT, VOLUME_INPUT):
        return candidate
    if candidate.startswith(("output:", "input:")) and len(candidate) > 7:
        return candidate
    return VOLUME_MASTER


def sanitise_fill_colour(value: str, fallback: str = "") -> str:
    """Empty means "use the button colour"; anything else must be a colour."""
    if not isinstance(value, str) or not value.strip():
        return ""
    candidate = value.strip()
    if not candidate.startswith("#"):
        candidate = "#" + candidate
    if COLOUR_RE.match(candidate):
        return candidate.upper()
    return fallback


def sanitise_label(text: str, fallback: str = "Button") -> str:
    """Make a label safe for the serial protocol and the 12-char display field."""
    if not isinstance(text, str):
        text = fallback
    text = _CONTROL_RE.sub("", text)
    text = text.replace("|", "/").strip()
    text = " ".join(text.split())
    text = text[:LABEL_MAX]
    return text or fallback


def sanitise_colour(value: str) -> str:
    if isinstance(value, str):
        candidate = value.strip()
        if not candidate.startswith("#"):
            candidate = "#" + candidate
        if COLOUR_RE.match(candidate):
            return candidate.upper()
    return DEFAULT_COLOUR


def _contrast(colour: str) -> str:
    """Black or white, whichever reads better on the given background."""
    value = sanitise_colour(colour).lstrip("#")
    r = int(value[0:2], 16)
    g = int(value[2:4], 16)
    b = int(value[4:6], 16)
    luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255
    return "#101319" if luminance > 0.6 else "#FFFFFF"


@dataclass
class Button:
    id: int
    label: str
    colour: str = DEFAULT_COLOUR
    icon: str = ""
    action: str = ACTION_CONTROLLER
    volume_target: str = VOLUME_MASTER
    fill_colour: str = ""
    text_colour: str = ""

    def normalised(self) -> "Button":
        return Button(
            id=self.id,
            label=sanitise_label(self.label, f"Button {self.id}"),
            colour=sanitise_colour(self.colour),
            icon=sanitise_icon(self.icon),
            action=sanitise_action(self.action),
            volume_target=sanitise_volume_target(self.volume_target),
            fill_colour=sanitise_fill_colour(self.fill_colour),
            text_colour=sanitise_fill_colour(self.text_colour),
        )

    @property
    def slider_colour(self) -> str:
        """Fill colour for the volume slider: the custom one, else the button's."""
        return self.fill_colour or self.colour

    @property
    def label_colour(self) -> str:
        """Label colour: the custom one, else whichever contrasts with the fill."""
        return self.text_colour or _contrast(self.colour)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "colour": self.colour,
            "icon": self.icon,
            "action": self.action,
            "volume_target": self.volume_target,
            "fill_colour": self.fill_colour,
            "text_colour": self.text_colour,
        }


@dataclass
class DeckConfig:
    device: str = "MacroDeck"
    version: int = CONFIG_VERSION
    pages: int = PAGE_COUNT
    buttons_per_page: int = BUTTONS_PER_PAGE
    buttons: list[Button] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.buttons:
            self.buttons = default_buttons()
        self.pages = max(1, len(self.buttons) // self.buttons_per_page)

    def add_page(self) -> int:
        """Append one page of default buttons and return the new page count."""
        if self.pages >= MAX_PAGES:
            raise ValueError(f"page limit is {MAX_PAGES}")

        start = self.pages * self.buttons_per_page
        for offset in range(self.buttons_per_page):
            button_id = start + offset + 1
            self.buttons.append(Button(button_id, f"Button {button_id}", DEFAULT_COLOUR))

        self.pages += 1
        return self.pages

    def remove_page(self, page: int) -> bool:
        """Remove a zero-based page and renumber the buttons after it."""
        if self.pages <= 1 or not 0 <= page < self.pages:
            return False

        start = page * self.buttons_per_page
        del self.buttons[start:start + self.buttons_per_page]

        for index, button in enumerate(self.buttons, start=1):
            button.id = index

        self.pages -= 1
        return True

    def button(self, button_id: int) -> Button:
        return self.buttons[button_id - 1]

    def page_buttons(self, page: int) -> list[Button]:
        start = page * self.buttons_per_page
        return self.buttons[start:start + self.buttons_per_page]

    def set_button(
        self,
        button_id: int,
        label: str,
        colour: str,
        icon: str = "",
        action: str = ACTION_CONTROLLER,
        volume_target: str = VOLUME_MASTER,
        fill_colour: str = "",
        text_colour: str = "",
    ) -> Button:
        button = Button(
            button_id,
            label,
            colour,
            icon,
            action,
            volume_target,
            fill_colour,
            text_colour,
        ).normalised()
        self.buttons[button_id - 1] = button
        return button

    def to_dict(self) -> dict[str, Any]:
        return {
            "device": self.device,
            "version": self.version,
            "pages": self.pages,
            "buttons_per_page": self.buttons_per_page,
            "buttons": [b.to_dict() for b in self.buttons],
        }

    @classmethod
    def from_dict(cls, data: Any) -> tuple["DeckConfig", list[str]]:
        warnings: list[str] = []

        if not isinstance(data, dict):
            raise ValueError("configuration root must be a JSON object")

        raw_buttons = data.get("buttons")
        if not isinstance(raw_buttons, list):
            raise ValueError("'buttons' must be a list")

        by_id: dict[int, Button] = {}

        for index, entry in enumerate(raw_buttons):
            if not isinstance(entry, dict):
                warnings.append(f"button entry {index} is not an object; ignored")
                continue

            raw_id = entry.get("id", index + 1)
            try:
                button_id = int(raw_id)
            except (TypeError, ValueError):
                warnings.append(f"button entry {index} has a non-numeric id; ignored")
                continue

            if not 1 <= button_id <= MAX_BUTTONS:
                warnings.append(f"button id {button_id} is out of range 1-{MAX_BUTTONS}; ignored")
                continue

            if button_id in by_id:
                warnings.append(f"duplicate button id {button_id}; later entry ignored")
                continue

            label = sanitise_label(entry.get("label", ""), f"Button {button_id}")
            colour = sanitise_colour(entry.get("colour", DEFAULT_COLOUR))
            by_id[button_id] = Button(
                button_id,
                label,
                colour,
                sanitise_icon(entry.get("icon", "")),
                sanitise_action(entry.get("action", ACTION_CONTROLLER)),
                sanitise_volume_target(entry.get("volume_target", VOLUME_MASTER)),
                sanitise_fill_colour(entry.get("fill_colour", "")),
                sanitise_fill_colour(entry.get("text_colour", "")),
            )

        highest = max(by_id) if by_id else 0
        pages = max(1, (highest + BUTTONS_PER_PAGE - 1) // BUTTONS_PER_PAGE)
        pages = min(pages, MAX_PAGES)
        total = pages * BUTTONS_PER_PAGE

        buttons: list[Button] = []
        for button_id in range(1, total + 1):
            if button_id in by_id:
                buttons.append(by_id[button_id])
            else:
                warnings.append(f"button {button_id} missing; default applied")
                buttons.append(Button(button_id, f"Button {button_id}", DEFAULT_COLOUR))

        config = cls(
            device=str(data.get("device", "MacroDeck")),
            version=int(data.get("version", CONFIG_VERSION) or CONFIG_VERSION),
            pages=pages,
            buttons_per_page=BUTTONS_PER_PAGE,
            buttons=buttons,
        )
        return config, warnings


def default_buttons() -> list[Button]:
    return [Button(i, f"Button {i}", DEFAULT_COLOUR) for i in range(1, BUTTON_COUNT + 1)]


def default_config() -> DeckConfig:
    return DeckConfig(buttons=default_buttons())


def load_config(path: Path) -> tuple[DeckConfig, list[str]]:
    """Load configuration, never raising. Corrupt files are preserved, not deleted."""
    path = Path(path)

    if not path.exists():
        config = default_config()
        save_config(path, config)
        return config, [f"no configuration found; created defaults at {path}"]

    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        return DeckConfig.from_dict(data)

    except (OSError, ValueError, json.JSONDecodeError) as error:
        backup = path.with_suffix(f".corrupt-{int(time.time())}.json")
        try:
            shutil.copy2(path, backup)
            note = f"configuration unreadable ({error}); backup kept at {backup}"
        except OSError:
            note = f"configuration unreadable ({error}); backup could not be written"

        config = default_config()
        save_config(path, config)
        return config, [note]


def save_config(path: Path, config: DeckConfig) -> None:
    """Write atomically so a crash mid-write cannot corrupt the file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(config.to_dict(), handle, indent=4)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())

    temporary.replace(path)


def default_config_path() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return base / "MacroDeck" / "config.json"
    return Path.home() / "Library" / "Application Support" / "MacroDeck" / "config.json"
