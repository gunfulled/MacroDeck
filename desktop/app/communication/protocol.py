"""Line protocol shared by the Arduino firmware and the desktop application.

Every message is ASCII, newline terminated, and at most MAX_LINE bytes.

Arduino -> desktop
    READY|<firmware>|<buttons>|<pages>
    LCD_ID|0x9341
    BTN|<id>|DOWN
    BTN|<id>|UP
    PAGE|<n>
    ACK|SET|<id>
    ERR|<code>|<detail>
    PONG|<millis>

desktop -> Arduino
    PAGE|<n>
    SET|<id>|<label>|<RRGGBB>
    SYNC
    PING
"""

from __future__ import annotations

from dataclasses import dataclass

from ..config.model import (
    BUTTON_COUNT,
    LABEL_MAX,
    MAX_BUTTONS,
    MAX_PAGES,
    PAGE_COUNT,
    sanitise_icon,
    sanitise_label,
)

MAX_LINE = 96
BAUD_RATE = 115200
_PRINTABLE = set(range(0x20, 0x7F))


class Event:
    """Base class for everything the Arduino can send."""


@dataclass(frozen=True)
class ReadyEvent(Event):
    firmware: str = "unknown"
    buttons: int = BUTTON_COUNT
    pages: int = PAGE_COUNT


@dataclass(frozen=True)
class ButtonEvent(Event):
    button_id: int
    pressed: bool


@dataclass(frozen=True)
class PageEvent(Event):
    page: int


@dataclass(frozen=True)
class PageCountEvent(Event):
    pages: int


@dataclass(frozen=True)
class AckEvent(Event):
    kind: str
    button_id: int | None = None


@dataclass(frozen=True)
class ErrorEvent(Event):
    code: str
    detail: str = ""


@dataclass(frozen=True)
class VolumeEvent(Event):
    button_id: int
    percent: int


@dataclass(frozen=True)
class PongEvent(Event):
    millis: int


@dataclass(frozen=True)
class LcdIdEvent(Event):
    controller_id: str


@dataclass(frozen=True)
class UnknownEvent(Event):
    raw: str


class LineDecoder:
    """Turns a byte stream into validated lines.

    Over-long input is discarded up to the next newline rather than being
    truncated, so a partial command can never be executed.
    """

    def __init__(self, max_line: int = MAX_LINE) -> None:
        self.max_line = max_line
        self._buffer = bytearray()
        self._overflow = False
        self.dropped = 0

    def reset(self) -> None:
        self._buffer.clear()
        self._overflow = False

    def feed(self, data: bytes) -> list[str]:
        lines: list[str] = []

        for byte in data:
            if byte == 0x0A:
                if self._overflow:
                    self._overflow = False
                    self.dropped += 1
                else:
                    text = self._buffer.decode("ascii", errors="replace").strip()
                    if text:
                        lines.append(text)
                self._buffer.clear()
                continue

            if byte == 0x0D:
                continue

            if byte not in _PRINTABLE:
                self._overflow = True
                self._buffer.clear()
                continue

            if len(self._buffer) >= self.max_line:
                self._overflow = True
                self._buffer.clear()
                continue

            self._buffer.append(byte)

        return lines


def parse_line(line: str) -> Event:
    parts = line.split("|")
    head = parts[0].upper()

    if head == "READY":
        firmware = parts[1] if len(parts) > 1 and parts[1] else "unknown"
        buttons = _to_int(parts[2], BUTTON_COUNT) if len(parts) > 2 else BUTTON_COUNT
        pages = _to_int(parts[3], PAGE_COUNT) if len(parts) > 3 else PAGE_COUNT
        return ReadyEvent(firmware, buttons, pages)

    if head == "VOL" and len(parts) >= 3:
        try:
            button_id = int(parts[1])
            percent = int(parts[2])
        except ValueError:
            return UnknownEvent(line)
        if not 1 <= button_id <= BUTTON_COUNT:
            return UnknownEvent(line)
        return VolumeEvent(button_id, max(0, min(100, percent)))

    if head == "BTN" and len(parts) >= 3:
        button_id = _to_int(parts[1], -1)
        state = parts[2].upper()
        if 1 <= button_id <= BUTTON_COUNT and state in ("DOWN", "UP"):
            return ButtonEvent(button_id, state == "DOWN")
        return UnknownEvent(line)

    if head == "PAGES" and len(parts) >= 2:
        pages = _to_int(parts[1], -1)
        if 1 <= pages <= MAX_PAGES:
            return PageCountEvent(pages)
        return UnknownEvent(line)

    if head == "PAGE" and len(parts) >= 2:
        page = _to_int(parts[1], -1)
        if 1 <= page <= MAX_PAGES:
            return PageEvent(page)
        return UnknownEvent(line)

    if head == "ACK":
        if len(parts) >= 3:
            return AckEvent(parts[1].upper(), _to_int(parts[2], None))
        if len(parts) == 2:
            return AckEvent("SET", _to_int(parts[1], None))
        return UnknownEvent(line)

    if head == "ERR" and len(parts) >= 2:
        return ErrorEvent(parts[1], parts[2] if len(parts) > 2 else "")

    if head == "PONG":
        return PongEvent(_to_int(parts[1], 0) if len(parts) >= 2 else 0)

    if head == "LCD_ID" and len(parts) >= 2:
        return LcdIdEvent(parts[1])

    return UnknownEvent(line)


def _to_int(value: str, default):
    try:
        return int(value.strip())
    except (TypeError, ValueError):
        return default


def encode_set(
    button_id: int,
    label: str,
    colour: str,
    icon: str = "",
    icon_code: int = 0,
    text_colour: str = "",
    action: str = "",
) -> str:
    if not 1 <= button_id <= MAX_BUTTONS:
        raise ValueError(f"button id {button_id} out of range")
    safe_label = sanitise_label(label, f"Button {button_id}")
    safe_colour = colour.lstrip("#").upper()
    if len(safe_colour) != 6 or any(c not in "0123456789ABCDEF" for c in safe_colour):
        raise ValueError(f"invalid colour {colour!r}")

    line = f"SET|{button_id}|{safe_label}|{safe_colour}"

    # Fields are positional: id, label, colour, icon, icon_code, text_colour,
    # action. Each placeholder is added at most once, so the action always lands
    # in field 7 where the firmware reads it. Adding the icon placeholder twice
    # pushed the action into field 9, which the firmware's 7-field split drops.
    has_icon = bool(icon or icon_code)

    if has_icon:
        safe_icon = sanitise_icon(icon)
        line += f"|{safe_icon}|{max(0, min(255, int(icon_code)))}"
    elif text_colour or action:
        line += "||0"

    if text_colour:
        safe_text = text_colour.lstrip("#").upper()
        if len(safe_text) == 6 and all(c in "0123456789ABCDEF" for c in safe_text):
            line += f"|{safe_text}"
        elif action:
            line += "|"
    elif action:
        line += "|"

    # Action is the seventh field: 1 tells the panel to show its own slider.
    if action:
        line += f"|{1 if action == 'volume' else 0}"

    return line


def encode_page(page: int) -> str:
    if not 1 <= page <= MAX_PAGES:
        raise ValueError(f"page {page} out of range")
    return f"PAGE|{page}"


def encode_pages(pages: int) -> str:
    if not 1 <= pages <= MAX_PAGES:
        raise ValueError(f"page count {pages} out of range 1-{MAX_PAGES}")
    return f"PAGES|{pages}"


def encode_sync() -> str:
    return "SYNC"


def encode_ping() -> str:
    return "PING"


__all__ = [
    "MAX_LINE",
    "BAUD_RATE",
    "LABEL_MAX",
    "Event",
    "ReadyEvent",
    "ButtonEvent",
    "PageEvent",
    "AckEvent",
    "ErrorEvent",
    "PongEvent",
    "LcdIdEvent",
    "UnknownEvent",
    "LineDecoder",
    "parse_line",
    "encode_set",
    "encode_page",
    "encode_sync",
    "encode_ping",
]
