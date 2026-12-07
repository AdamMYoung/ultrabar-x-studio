#!/usr/bin/env python3
"""Fail a release whose files do not match what the updater expects.

Usage: ``check_release_assets.py <folder with the files to upload>``.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

REQUIRED = (
    "SHA256SUMS",
    "UltraBarXStudio-windows-x64.exe",
    "UltraBarXStudio-macos-arm64",
    "ultrabarx-studio.flatpak",
)


def problems(folder: Path) -> list[str]:
    """Every way ``folder`` breaks the contract (empty when it is fine)."""
    files = [p for p in folder.rglob("*") if p.is_file()]
    names = Counter(p.name for p in files)
    found = [f"missing {name}" for name in REQUIRED if name not in names]
    found += [f"two files are called {n}" for n, count in sorted(names.items()) if count > 1]
    found += [
        f"unexpected installer name {n}"
        for n in sorted(names)
        if n.startswith("UltraBarXStudio") and n not in REQUIRED
    ]
    sums = folder / "SHA256SUMS"
    if sums.is_file():
        listed = {
            Path(line.split(maxsplit=1)[1].strip()).name
            for line in sums.read_text().splitlines()
            if " " in line
        }
        found += [
            f"SHA256SUMS does not list {n}"
            for n in sorted(names)
            if n != "SHA256SUMS" and n not in listed
        ]
    return found


def main(argv: list[str]) -> int:
    """Print problems and return 1 if there are any."""
    if len(argv) != 1:
        print("usage: check_release_assets.py <folder>")
        return 2
    found = problems(Path(argv[0]))
    for problem in found:
        print(f"release assets: {problem}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
