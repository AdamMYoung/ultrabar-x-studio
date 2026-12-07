"""XDG autostart: a ``.desktop`` file in ``~/.config/autostart``."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

ENTRY = "io.github.AdamMYoung.UltraBarXStudio.desktop"


def _quote(arg: str) -> str:
    """Quote one ``Exec`` argument following the Desktop Entry specification."""
    arg = arg.replace("%", "%%")
    if not any(c in arg for c in " \t\n\"'\\><~|&;$*?#()`"):
        return arg
    for char in ("\\", '"', "`", "$"):
        arg = arg.replace(char, "\\" + char)
    # Backslashes are escaped once more by the file format itself.
    return '"' + arg.replace("\\", "\\\\") + '"'


class XdgAutostart:
    """Login entry for Linux desktops."""

    supported = True

    def __init__(self, directory: Path, command: Sequence[str]) -> None:
        """``directory`` is the autostart folder."""
        self._path = directory / ENTRY
        self._command = list(command)

    def is_enabled(self) -> bool:
        """True when our file exists."""
        return self._path.is_file()

    def set_enabled(self, enabled: bool) -> None:
        """Write or delete the file."""
        if not enabled:
            self._path.unlink(missing_ok=True)
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        command = " ".join(_quote(a) for a in self._command)
        self._path.write_text(
            "[Desktop Entry]\nType=Application\nName=UltraBar X Studio\n"
            f"Exec={command}\nX-GNOME-Autostart-enabled=true\n",
            encoding="utf-8",
        )
