"""macOS LaunchAgent plist."""

from __future__ import annotations

import plistlib
from collections.abc import Sequence
from pathlib import Path

LABEL = "io.github.AdamMYoung.UltraBarXStudio"


class LaunchAgentAutostart:
    """Login entry in ``~/Library/LaunchAgents``."""

    supported = True

    def __init__(self, directory: Path, command: Sequence[str]) -> None:
        """``directory`` is the LaunchAgents folder."""
        self._path = directory / f"{LABEL}.plist"
        self._command = list(command)

    def is_enabled(self) -> bool:
        """True when our plist exists."""
        return self._path.is_file()

    def set_enabled(self, enabled: bool) -> None:
        """Write or delete the plist (takes effect at the next login)."""
        if not enabled:
            self._path.unlink(missing_ok=True)
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        agent = {"Label": LABEL, "ProgramArguments": self._command, "RunAtLoad": True}
        self._path.write_bytes(plistlib.dumps(agent))
