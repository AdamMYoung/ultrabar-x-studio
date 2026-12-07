#!/usr/bin/env python3
"""Regenerate the Windows and macOS icons from the Flatpak SVG (run after changing it)."""

from __future__ import annotations

import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "packaging" / "flatpak" / "io.github.AdamMYoung.UltraBarXStudio.svg"
OUTPUT = ROOT / "packaging" / "pyinstaller"


ICNS_SIZES = ((b"ic07", 128), (b"ic08", 256), (b"ic09", 512), (b"ic10", 1024))
"""Apple's icon entry types that hold a plain PNG, with their pixel sizes."""


def _render(renderer: QSvgRenderer, size: int) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    return image


def _png(image: QImage) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data.data())


def icns(entries: list[tuple[bytes, bytes]]) -> bytes:
    """An ``.icns`` file: a header, then each entry as type, length and PNG data."""
    body = b"".join(kind + struct.pack(">I", len(png) + 8) + png for kind, png in entries)
    return b"icns" + struct.pack(">I", len(body) + 8) + body


def main() -> None:
    """Write ``icon.ico`` (256 px) and ``icon.icns`` (128 to 1024 px)."""
    _app = QGuiApplication.instance() or QGuiApplication([])
    renderer = QSvgRenderer(str(SOURCE))
    if not renderer.isValid() or not _render(renderer, 256).save(str(OUTPUT / "icon.ico")):
        raise SystemExit("could not render the SVG into icon.ico")
    entries = [(kind, _png(_render(renderer, size))) for kind, size in ICNS_SIZES]
    (OUTPUT / "icon.icns").write_bytes(icns(entries))


if __name__ == "__main__":
    main()
