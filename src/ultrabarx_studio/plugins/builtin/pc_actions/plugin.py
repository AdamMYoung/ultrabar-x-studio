"""PC actions plugin."""

from __future__ import annotations

import shlex

from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.models import ParamSpec
from ultrabarx_studio.domain.ports import PlatformServices
from ultrabarx_studio.plugins.api import Capability, Plugin, PluginContext, PluginManifest


class OpenUrl:
    """Open a URL in the default browser."""

    id = "pc.open_url"
    title = "Open website"
    params = (ParamSpec("url", "Web address", help="http or https only"),)

    def __init__(self, platform: PlatformServices) -> None:
        """Bind to the OS services."""
        self._platform = platform

    async def run(self, params: dict[str, str]) -> None:
        """Open ``params['url']`` (http/https only)."""
        url = params.get("url", "")
        if not url.startswith(("http://", "https://")):
            raise ActionError("Only http(s) URLs can be opened.")
        await self._platform.open_url(url)


class LaunchProgram:
    """Start a program."""

    id = "pc.launch_program"
    title = "Open program"
    params = (ParamSpec("command", "Command", help="Program and arguments"),)

    def __init__(self, platform: PlatformServices) -> None:
        """Bind to the OS services."""
        self._platform = platform

    async def run(self, params: dict[str, str]) -> None:
        """Run ``params['command']`` (split shell-style, never via a shell)."""
        parts = shlex.split(params.get("command", ""))
        if not parts:
            raise ActionError("No program given.")
        await self._platform.launch_program(parts[0], parts[1:])


class SetVolume:
    """Set master volume."""

    id = "pc.set_volume"
    title = "Set volume"
    params = (ParamSpec("percent", "Volume (0-100)"),)

    def __init__(self, platform: PlatformServices) -> None:
        """Bind to the OS services."""
        self._platform = platform

    async def run(self, params: dict[str, str]) -> None:
        """Set volume to ``params['percent']`` (0-100)."""
        try:
            percent = int(params.get("percent", ""))
        except ValueError:
            raise ActionError("Volume must be a whole number.") from None
        if not 0 <= percent <= 100:
            raise ActionError("Volume must be between 0 and 100.")
        await self._platform.set_volume(percent)


class ToggleMute:
    """Toggle master mute."""

    id = "pc.toggle_mute"
    title = "Mute / unmute"

    def __init__(self, platform: PlatformServices) -> None:
        """Bind to the OS services."""
        self._platform = platform

    async def run(self, params: dict[str, str]) -> None:
        """Toggle mute."""
        await self._platform.toggle_mute()


class PcActionsPlugin(Plugin):
    """Contributes the PC actions."""

    manifest = PluginManifest(
        id="pc_actions",
        name="PC actions",
        version="0.1.0",
        description="Open websites and programs, control volume.",
        capabilities=frozenset({Capability.ACTIONS, Capability.PLATFORM}),
    )

    async def start(self, ctx: PluginContext) -> None:
        """Register every action."""
        for cls in (OpenUrl, LaunchProgram, SetVolume, ToggleMute):
            ctx.register_action(cls(ctx.platform))
