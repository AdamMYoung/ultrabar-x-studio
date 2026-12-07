"""Write the Flatpak module that installs Studio's Python dependencies from ``uv.lock``.

The Flatpak build has no network, so every wheel is listed with its URL and hash. Taking them
from the lock file ships exactly what is tested. PySide6 is left out: the PySide base app
provides it. Run ``make flatpak-deps`` after changing dependencies.
"""

from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path
from typing import Any

from packaging.markers import Marker
from packaging.tags import Tag, compatible_tags, cpython_tags
from packaging.utils import parse_wheel_filename

ROOT = Path(__file__).parents[1]
OUTPUT = ROOT / "packaging" / "flatpak" / "python-deps.json"
PROJECT = "ultrabarx-studio"
EXTRAS = ("gui",)
PROVIDED = frozenset({"pyside6", "pyside6-addons", "pyside6-essentials", "shiboken6"})
PYTHON = (3, 13)
"""Python version of the runtime named in the manifest."""
ARCHES = ("x86_64", "aarch64")
GLIBC_MINOR = 40


def _environment(arch: str) -> dict[str, str]:
    version = ".".join(map(str, PYTHON))
    return {
        "implementation_name": "cpython",
        "implementation_version": f"{version}.0",
        "os_name": "posix",
        "platform_machine": arch,
        "platform_python_implementation": "CPython",
        "platform_release": "",
        "platform_system": "Linux",
        "platform_version": "",
        "python_full_version": f"{version}.0",
        "python_version": version,
        "sys_platform": "linux",
        "extra": "",
    }


def closure(lock: dict[str, Any], arch: str) -> dict[str, dict[str, Any]]:
    """Locked packages Studio needs at run time on ``arch``, by name."""
    packages = {p["name"]: p for p in lock["package"]}
    environment = _environment(arch)
    root = packages[PROJECT]
    queue = list(root.get("dependencies", []))
    for extra in EXTRAS:
        queue += root.get("optional-dependencies", {}).get(extra, [])
    found: dict[str, dict[str, Any]] = {}
    seen_extras: set[tuple[str, str]] = set()
    while queue:
        wanted = queue.pop()
        name = wanted["name"]
        marker = wanted.get("marker")
        if name in PROVIDED or (marker and not Marker(marker).evaluate(environment)):
            continue
        package = packages[name]
        if name not in found:
            found[name] = package
            queue += package.get("dependencies", [])
        for extra in wanted.get("extra", []):
            if (name, extra) not in seen_extras:
                seen_extras.add((name, extra))
                queue += package.get("optional-dependencies", {}).get(extra, [])
    return found


def _supported(arch: str) -> list[Tag]:
    platforms = [f"manylinux_2_{minor}_{arch}" for minor in range(GLIBC_MINOR, 4, -1)]
    platforms += [f"manylinux2014_{arch}", f"linux_{arch}"]
    interpreter = f"cp{PYTHON[0]}{PYTHON[1]}"
    return [
        *cpython_tags(PYTHON, [interpreter, "abi3", "none"], platforms),
        *compatible_tags(PYTHON, interpreter, platforms),
    ]


def pick_wheel(package: dict[str, Any], arch: str) -> dict[str, str]:
    """The best locked wheel for ``arch``; fails loudly if there is none."""
    rank = {tag: index for index, tag in enumerate(_supported(arch))}
    candidates = []
    for wheel in package.get("wheels", []):
        filename = wheel["url"].rsplit("/", 1)[1]
        tags = parse_wheel_filename(filename)[3]
        best = min((rank[t] for t in tags if t in rank), default=None)
        if best is not None:
            candidates.append((best, wheel))
    if not candidates:
        raise ValueError(f"No {arch} wheel for {package['name']} {package['version']}")
    return min(candidates, key=lambda c: c[0])[1]


def module(lock: dict[str, Any]) -> dict[str, Any]:
    """The Flatpak module installing every dependency wheel."""
    chosen: dict[str, set[str]] = {}
    hashes: dict[str, str] = {}
    for arch in ARCHES:
        for package in closure(lock, arch).values():
            wheel = pick_wheel(package, arch)
            chosen.setdefault(wheel["url"], set()).add(arch)
            hashes[wheel["url"]] = wheel["hash"].removeprefix("sha256:")
    sources = []
    for url in sorted(chosen, key=lambda u: u.rsplit("/", 1)[1].lower()):
        source: dict[str, Any] = {"type": "file", "url": url, "sha256": hashes[url]}
        if chosen[url] != set(ARCHES):
            source["only-arches"] = sorted(chosen[url])
        sources.append(source)
    return {
        "name": "python-dependencies",
        "buildsystem": "simple",
        "build-commands": ["pip3 install --no-deps --no-index --prefix=${FLATPAK_DEST} *.whl"],
        "sources": sources,
    }


def render(lock_file: Path = ROOT / "uv.lock") -> str:
    """The JSON text of the module for ``lock_file``."""
    lock = tomllib.loads(lock_file.read_text(encoding="utf-8"))
    return json.dumps(module(lock), indent=2) + "\n"


def main(argv: list[str]) -> int:
    """Write the module, or with ``--check`` only report whether it is current."""
    text = render()
    if "--check" in argv:
        current = OUTPUT.exists() and OUTPUT.read_text(encoding="utf-8") == text
        if not current:
            print("python-deps.json is out of date; run `make flatpak-deps`", file=sys.stderr)
        return 0 if current else 1
    OUTPUT.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
