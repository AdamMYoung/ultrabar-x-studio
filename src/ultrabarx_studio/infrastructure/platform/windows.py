"""Windows. Volume control is a follow-up ticket (needs a COM audio binding)."""

from __future__ import annotations

from ultrabarx_studio.infrastructure.platform.base import SubprocessPlatform


class WindowsPlatform(SubprocessPlatform):
    """URLs and programs work via the shared base; volume reports unsupported until ticket B02."""
