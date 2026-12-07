"""Where Studio cannot register itself (Flatpak until the background portal is wired)."""

from __future__ import annotations


class UnsupportedAutostart:
    """Reports itself unsupported and refuses to enable."""

    supported = False

    def is_enabled(self) -> bool:
        """Never."""
        return False

    def set_enabled(self, enabled: bool) -> None:
        """Disabling is a no-op; enabling fails."""
        if enabled:
            raise OSError("Starting at login is not supported on this installation.")
