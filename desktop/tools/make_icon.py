"""Generate the application icon.

Draws a 1024px master with Qt, writes PNG sizes, assembles MacroDeck.icns with
iconutil on macOS, and always writes a multi-size MacroDeck.ico so a Windows
build can be produced from any platform.
"""

from __future__ import annotations

import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import QApplication

OUT = Path(__file__).resolve().parent.parent / "packaging"
SIZES = [16, 32, 64, 128, 256, 512, 1024]
ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]


def png_bytes(image: QImage) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    buffer.close()
    return bytes(data)


def write_ico(path: Path, sizes: list[int]) -> None:
    """Write a multi-size ICO with PNG-compressed entries.

    Windows Vista and later read PNG payloads directly, which keeps the file
    small and avoids hand-rolling BMP masks for every size.
    """
    payloads = [png_bytes(draw(size)) for size in sizes]

    header = struct.pack("<HHH", 0, 1, len(payloads))
    offset = len(header) + 16 * len(payloads)

    entries = b""
    for size, payload in zip(sizes, payloads):
        dimension = 0 if size >= 256 else size
        entries += struct.pack(
            "<BBBBHHII",
            dimension,
            dimension,
            0,
            0,
            1,
            32,
            len(payload),
            offset,
        )
        offset += len(payload)

    path.write_bytes(header + entries + b"".join(payloads))


def draw(size: int) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)

    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

    margin = size * 0.06
    radius = size * 0.22
    body = QRectF(margin, margin, size - 2 * margin, size - 2 * margin)

    gradient = QLinearGradient(body.topLeft(), body.bottomRight())
    gradient.setColorAt(0.0, QColor("#2b3550"))
    gradient.setColorAt(1.0, QColor("#12151c"))

    path = QPainterPath()
    path.addRoundedRect(body, radius, radius)
    painter.fillPath(path, gradient)

    painter.setPen(QColor("#3a4560"))
    painter.drawPath(path)

    cell = (size - 2 * margin) * 0.30
    gap = (size - 2 * margin) * 0.06
    start_x = margin + (size - 2 * margin - (2 * cell + gap)) / 2
    start_y = margin + (size - 2 * margin - (3 * cell + 2 * gap)) / 2

    colours = ["#4f7cff", "#34d399", "#fbbf24", "#f87171", "#a78bfa", "#22d3ee"]
    index = 0
    for row in range(3):
        for column in range(2):
            rect = QRectF(
                start_x + column * (cell + gap),
                start_y + row * (cell + gap),
                cell,
                cell,
            )
            tile = QPainterPath()
            tile.addRoundedRect(rect, cell * 0.22, cell * 0.22)
            painter.fillPath(tile, QColor(colours[index]))
            index += 1

    painter.end()
    return image


def main() -> int:
    app = QApplication.instance() or QApplication([])
    OUT.mkdir(parents=True, exist_ok=True)

    master = draw(1024)
    master.save(str(OUT / "MacroDeck.png"))

    if sys.platform == "darwin" and shutil.which("iconutil"):
        with tempfile.TemporaryDirectory() as tmp:
            iconset = Path(tmp) / "MacroDeck.iconset"
            iconset.mkdir()
            for size in SIZES:
                draw(size).save(str(iconset / f"icon_{size}x{size}.png"))
                if size <= 512:
                    draw(size * 2).save(str(iconset / f"icon_{size}x{size}@2x.png"))
            subprocess.run(
                ["iconutil", "-c", "icns", str(iconset), "-o", str(OUT / "MacroDeck.icns")],
                check=True,
            )
        print(f"wrote {OUT / 'MacroDeck.icns'}")

    if sys.platform == "win32":
        from PySide6.QtGui import QIcon

        icon = QIcon()
        for size in SIZES:
            icon.addPixmap(draw(size).pixmap(size, size))

    ico = OUT / "MacroDeck.ico"
    write_ico(ico, ICO_SIZES)
    print(f"wrote {ico}")

    print(f"wrote {OUT / 'MacroDeck.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
