"""PC actions plugin."""

from __future__ import annotations

import asyncio
import json
import shlex
from typing import Any

from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.models import ParamSpec
from ultrabarx_studio.domain.ports import PlatformServices
from ultrabarx_studio.plugins.api import Capability, Plugin, PluginContext, PluginManifest

MAX_DELAY = 60.0
MAX_STEPS = 20
DEFAULT_STEP = 5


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


class _StepVolume:
    """Move the volume one step; bind one to each direction of a dial."""

    params = (ParamSpec("step", "Step in percent", required=False),)
    direction = 1

    def __init__(self, platform: PlatformServices) -> None:
        """Bind to the OS services."""
        self._platform = platform

    async def run(self, params: dict[str, str]) -> None:
        """Change the volume by ``params['step']`` percent (default 5)."""
        try:
            step = int(params.get("step") or DEFAULT_STEP)
        except ValueError:
            raise ActionError("The step must be a whole number.") from None
        if not 1 <= step <= 100:
            raise ActionError("The step must be between 1 and 100.")
        await self._platform.change_volume(self.direction * step)


class VolumeUp(_StepVolume):
    """Turn the volume up."""

    id = "pc.volume_up"
    title = "Volume up"


class VolumeDown(_StepVolume):
    """Turn the volume down."""

    id = "pc.volume_down"
    title = "Volume down"
    direction = -1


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


class Delay:
    """Wait a short time (useful inside a sequence)."""

    id = "pc.delay"
    title = "Wait"
    params = (ParamSpec("seconds", "Seconds (0-60)"),)

    async def run(self, params: dict[str, str]) -> None:
        """Sleep for ``params['seconds']``."""
        try:
            seconds = float(params.get("seconds", ""))
        except ValueError:
            raise ActionError("Seconds must be a number.") from None
        if not 0 <= seconds <= MAX_DELAY:
            raise ActionError(f"Seconds must be between 0 and {MAX_DELAY}.")
        await asyncio.sleep(seconds)


class Sequence:
    """Run several of this plugin's actions one after another."""

    id = "pc.sequence"
    title = "Run a sequence"
    params = (
        ParamSpec(
            "steps",
            "Steps",
            help='JSON list, e.g. [{"action": "pc.set_volume", "params": {"percent": "20"}}]',
        ),
    )

    def __init__(self, actions: dict[str, Any]) -> None:
        """Choose from ``actions`` (id -> handler); a sequence cannot contain itself."""
        self._actions = actions

    async def run(self, params: dict[str, str]) -> None:
        """Run each step; the first failing step stops the sequence."""
        try:
            steps = json.loads(params.get("steps", ""))
        except ValueError:
            raise ActionError("Steps must be valid JSON.") from None
        if not isinstance(steps, list) or not steps or len(steps) > MAX_STEPS:
            raise ActionError(f"Give between 1 and {MAX_STEPS} steps.")
        for step in steps:
            if not isinstance(step, dict) or step.get("action") not in self._actions:
                raise ActionError(f"Unknown step: {step!r}")
            args = {str(k): str(v) for k, v in dict(step.get("params", {})).items()}
            await self._actions[step["action"]].run(args)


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
        handlers: dict[str, Any] = {}
        for cls in (OpenUrl, LaunchProgram, SetVolume, VolumeUp, VolumeDown, ToggleMute):
            handler = cls(ctx.platform)
            handlers[handler.id] = handler
        handlers[Delay.id] = Delay()
        for handler in handlers.values():
            ctx.register_action(handler)
        ctx.register_action(Sequence(handlers))
