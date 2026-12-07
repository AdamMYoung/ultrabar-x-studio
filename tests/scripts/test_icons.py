"""The committed icons are well formed; PyInstaller only finds out on Windows and macOS."""

import struct
from pathlib import Path

ICONS = Path(__file__).resolve().parents[2] / "packaging" / "pyinstaller"


def test_icns_entries_are_pngs_that_fill_the_file():
    data = (ICONS / "icon.icns").read_bytes()
    assert data[:4] == b"icns" and struct.unpack(">I", data[4:8])[0] == len(data)
    kinds, offset = [], 8
    while offset < len(data):
        kind, length = data[offset : offset + 4], struct.unpack(">I", data[offset + 4 : offset + 8])
        assert data[offset + 8 : offset + 12] == b"\x89PNG"
        kinds.append(kind)
        offset += length[0]
    assert kinds == [b"ic07", b"ic08", b"ic09", b"ic10"] and offset == len(data)


def test_ico_holds_one_256_pixel_image():
    data = (ICONS / "icon.ico").read_bytes()
    assert data[:6] == b"\x00\x00\x01\x00\x01\x00" and data[6:8] == b"\x00\x00"  # 0 means 256
