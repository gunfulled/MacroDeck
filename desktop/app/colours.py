"""Colour maths shared by the config model and the UI.

One implementation of "which text colour reads on this background", so the
editor preview, the dashboard grid, the tester and the volume slider can never
disagree with each other or with the panel.

Contrast uses the WCAG 2.1 relative-luminance formula rather than the older
0.299/0.587/0.114 luma weighting. The two disagree on saturated colours — pure
red scores 0.213 by WCAG but 0.299 by luma — and WCAG is the one that matches
what the eye does, so a bright yellow gets dark text and a deep blue gets light
text without a hand-tuned threshold.

Pure Python, no Qt, so the config model stays importable without a GUI.
"""

from __future__ import annotations

DARK_TEXT = "#101319"
LIGHT_TEXT = "#FFFFFF"

# WCAG 2.1 minimum for normal-size text. Used only for reporting, never to
# reject a colour: the user may pick anything they like.
AA_NORMAL = 4.5
AA_LARGE = 3.0


def parse(colour: str) -> tuple[int, int, int] | None:
    """Parse '#RRGGBB' or 'RRGGBB' into 0-255 channels, or None if malformed."""
    if not isinstance(colour, str):
        return None
    value = colour.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(channel * 2 for channel in value)
    if len(value) != 6:
        return None
    try:
        return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))
    except ValueError:
        return None


def _channel(value: int) -> float:
    """Linearise one sRGB channel, as WCAG 2.1 requires."""
    srgb = value / 255.0
    if srgb <= 0.03928:
        return srgb / 12.92
    return ((srgb + 0.055) / 1.055) ** 2.4


def relative_luminance(colour: str) -> float:
    """WCAG relative luminance, 0.0 (black) to 1.0 (white)."""
    channels = parse(colour)
    if channels is None:
        return 0.0
    red, green, blue = (_channel(value) for value in channels)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast_ratio(first: str, second: str) -> float:
    """WCAG contrast ratio between two colours, 1.0 to 21.0."""
    a = relative_luminance(first)
    b = relative_luminance(second)
    lighter, darker = (a, b) if a >= b else (b, a)
    return (lighter + 0.05) / (darker + 0.05)


def is_bright(colour: str, threshold: float = 0.5) -> bool:
    """True when the colour is light enough that dark text reads better."""
    return relative_luminance(colour) > threshold


def readable_text_colour(
    background: str,
    dark: str = DARK_TEXT,
    light: str = LIGHT_TEXT,
) -> str:
    """Whichever of ``dark`` or ``light`` contrasts more with ``background``.

    Picking by measured contrast rather than a luminance threshold means the
    result is correct at the crossover too, where a fixed cut-off can choose the
    marginally worse option.
    """
    if parse(background) is None:
        return light
    return dark if contrast_ratio(background, dark) >= contrast_ratio(background, light) else light


def mix(first: str, second: str, amount: float) -> str:
    """Blend two colours; ``amount`` 0.0 is all ``first``, 1.0 all ``second``."""
    a = parse(first)
    b = parse(second)
    if a is None or b is None:
        return first
    amount = max(0.0, min(1.0, amount))
    blended = tuple(round(x + (y - x) * amount) for x, y in zip(a, b))
    return "#{:02X}{:02X}{:02X}".format(*blended)


def hover_border(background: str) -> str:
    """A border that reads against the button without flashing pure white.

    Light buttons get a darkened edge, dark buttons a lightened one, so the
    hover state is visible on both instead of vanishing on pale colours.
    """
    if is_bright(background):
        return mix(background, "#000000", 0.45)
    return mix(background, "#FFFFFF", 0.55)


__all__ = [
    "AA_LARGE",
    "AA_NORMAL",
    "DARK_TEXT",
    "LIGHT_TEXT",
    "contrast_ratio",
    "hover_border",
    "is_bright",
    "mix",
    "parse",
    "readable_text_colour",
    "relative_luminance",
]
