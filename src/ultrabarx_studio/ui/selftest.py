"""``--self-test``: prove a packaged build can load its plugins and both interfaces.

Used by the release workflow against the frozen executable, where missing plugin metadata or Qt
modules would otherwise only show up on a user's machine. It opens no window. Windowed Windows
builds have no console, so the result also goes to an optional report file, which the workflow
requires: an executable that does nothing at all exits successfully too.
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import NoReturn

from PySide6.QtWidgets import QApplication

from ultrabarx_studio.app import Studio, build_studio, update_verification_problem
from ultrabarx_studio.ui.main_window import MainWindow
from ultrabarx_studio.ui.qml_app import load_engine

BUILTIN_PLUGINS = ("home_assistant", "pc_actions", "system_metrics")


async def problems(studio: Studio) -> list[str]:
    """What is broken, as readable lines; empty means the build is usable."""
    found = []
    await studio.plugins.start(studio.plugin_classes)
    try:
        found += [
            f"built-in plugin {i} did not start: {studio.plugins.failed.get(i, 'not found')}"
            for i in BUILTIN_PLUGINS
            if i not in studio.plugins.running
        ]
        MainWindow().deleteLater()
        engine, _ = load_engine(studio)
        if not engine.rootObjects():
            found.append("the QML interface did not load")
        engine.deleteLater()
        # Only installer builds update themselves, so only they must be able to verify.
        if getattr(sys, "frozen", False) and (problem := update_verification_problem()):
            found.append(problem)
    finally:
        await studio.plugins.stop()
    return found


def main(report: Path | None = None, build: Callable[..., Studio] = build_studio) -> int:
    """Run the checks against a throwaway configuration and return the exit code."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QUICK_BACKEND", "software")
    app = QApplication.instance() or QApplication(sys.argv)
    with tempfile.TemporaryDirectory() as folder:
        found = asyncio.run(problems(build(data_dir=Path(folder))))
    app.processEvents()
    lines = [f"self-test: {line}" for line in found]
    lines.append("self-test failed" if found else "self-test passed")
    text = "\n".join(lines)
    print(text, file=sys.stderr if found else sys.stdout)
    if report is not None:
        report.write_text(text + "\n", encoding="utf-8")
    return 1 if found else 0


def run_from(argv: list[str]) -> NoReturn:
    """Handle ``--self-test [report-file]`` for an entry point and exit."""
    rest = argv[argv.index("--self-test") + 1 :]
    sys.exit(main(Path(rest[0]) if rest else None))
