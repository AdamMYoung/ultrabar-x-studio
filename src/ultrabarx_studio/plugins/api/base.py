"""Base class every plugin extends."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from ultrabarx_studio.plugins.api.context import PluginContext
from ultrabarx_studio.plugins.api.manifest import PluginManifest


class Plugin(ABC):
    """A unit of extension. Register contributions in :meth:`start`, release in :meth:`stop`."""

    manifest: ClassVar[PluginManifest]

    @abstractmethod
    async def start(self, ctx: PluginContext) -> None:
        """Called once after load. Register metric sources/actions and start background work."""

    async def stop(self) -> None:  # noqa: B027 - optional hook, intentionally empty
        """Called on shutdown. Cancel background tasks and close connections."""
