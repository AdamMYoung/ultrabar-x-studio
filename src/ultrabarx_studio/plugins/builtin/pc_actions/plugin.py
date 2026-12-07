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
SITES = {
    "https://www.youtube.com": "YouTube",
    "https://mail.google.com": "Gmail",
    "https://github.com": "GitHub",
    "https://open.spotify.com": "Spotify",
}


DEFAULT_DEVICE = "default"
OUTPUT = ParamSpec("device", "Output", required=False, kind="choice", default=DEFAULT_DEVICE)
MICROPHONE = ParamSpec(
    "device", "Microphone", required=False, kind="choice", default=DEFAULT_DEVICE
)
STEP = ParamSpec(
    "step", "Step (%)", required=False, kind="number", default=str(DEFAULT_STEP), minimum=1
)


class OpenUrl:
    """Open a URL in the default browser."""

    id = "pc.open_url"
    title = "Open website"
    params = (ParamSpec("url", "Web address", help="http or https only", presets=tuple(SITES)),)

    def __init__(self, platform: PlatformServices) -> None:
        """Bind to the OS services."""
        self._platform = platform

    def label(self, param: str, value: str) -> str:
        """The site's name for a ready-made address."""
        return SITES.get(value, value)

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
    params = (ParamSpec("command", "Program", help="Program and arguments"),)

    def __init__(self, platform: PlatformServices) -> None:
        """Bind to the OS services."""
        self._platform = platform
        self._names: dict[str, str] = {}

    async def suggest(self, param: str) -> list[str]:
        """The installed programs, by name."""
        if param != "command":
            return []
        self._names = {command: name for name, command in await self._platform.applications()}
        return list(self._names)

    def label(self, param: str, value: str) -> str:
        """The program's name, once it has been listed."""
        return self._names.get(value, value)

    async def run(self, params: dict[str, str]) -> None:
        """Run ``params['command']`` (split shell-style, never via a shell)."""
        parts = shlex.split(params.get("command", ""))
        if not parts:
            raise ActionError("No program given.")
        await self._platform.launch_program(parts[0], parts[1:])


class _Audio:
    """An action on an output or, with ``mic``, a microphone."""

    mic = False

    def __init__(self, platform: PlatformServices) -> None:
        """Bind to the OS services."""
        self._platform = platform
        self._names: dict[str, str] = {}

    async def suggest(self, param: str) -> list[str]:
        """The default device and every device that can be chosen."""
        if param != "device":
            return []
        self._names = dict(await self._platform.audio_devices(mic=self.mic))
        return [DEFAULT_DEVICE, *self._names]

    def label(self, param: str, value: str) -> str:
        """A device's name."""
        if param == "device" and value == DEFAULT_DEVICE:
            return "System default"
        return self._names.get(value, value)

    @staticmethod
    def _device(params: dict[str, str]) -> str:
        chosen = params.get("device", "")
        return "" if chosen == DEFAULT_DEVICE else chosen


class SetVolume(_Audio):
    """Set master volume."""

    id = "pc.set_volume"
    title = "Set volume"
    params = (ParamSpec("percent", "Volume (%)", kind="number", default="50"), OUTPUT)

    async def run(self, params: dict[str, str]) -> None:
        """Set volume to ``params['percent']`` (0-100)."""
        try:
            percent = int(params.get("percent", ""))
        except ValueError:
            raise ActionError("Volume must be a whole number.") from None
        if not 0 <= percent <= 100:
            raise ActionError("Volume must be between 0 and 100.")
        await self._platform.set_volume(percent, self._device(params))


class _StepVolume(_Audio):
    """Move the volume one step; bind one to each direction of a dial."""

    params: tuple[ParamSpec, ...] = (STEP, OUTPUT)
    direction = 1

    async def run(self, params: dict[str, str]) -> None:
        """Change the volume by ``params['step']`` percent (default 5)."""
        try:
            step = int(params.get("step") or DEFAULT_STEP)
        except ValueError:
            raise ActionError("The step must be a whole number.") from None
        if not 1 <= step <= 100:
            raise ActionError("The step must be between 1 and 100.")
        await self._platform.change_volume(
            self.direction * step, self._device(params), mic=self.mic
        )


class VolumeUp(_StepVolume):
    """Turn the volume up."""

    id = "pc.volume_up"
    title = "Volume up"


class VolumeDown(_StepVolume):
    """Turn the volume down."""

    id = "pc.volume_down"
    title = "Volume down"
    direction = -1


class MicVolumeUp(_StepVolume):
    """Turn the microphone up."""

    id = "pc.mic_volume_up"
    title = "Microphone up"
    params = (STEP, MICROPHONE)
    mic = True


class MicVolumeDown(MicVolumeUp):
    """Turn the microphone down."""

    id = "pc.mic_volume_down"
    title = "Microphone down"
    direction = -1


class ToggleMute(_Audio):
    """Toggle master mute."""

    id = "pc.toggle_mute"
    title = "Mute / unmute"
    params: tuple[ParamSpec, ...] = (OUTPUT,)

    async def run(self, params: dict[str, str]) -> None:
        """Toggle mute."""
        await self._platform.toggle_mute(self._device(params), mic=self.mic)


class ToggleMicMute(ToggleMute):
    """Toggle the microphone."""

    id = "pc.toggle_mic_mute"
    title = "Mute / unmute microphone"
    params = (MICROPHONE,)
    mic = True


class Delay:
    """Wait a short time (useful inside a sequence)."""

    id = "pc.delay"
    title = "Wait"
    params = (
        ParamSpec("seconds", "Seconds (0-60)", default="1", presets=("1", "2", "5", "10", "30")),
    )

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
        classes = (OpenUrl, LaunchProgram, SetVolume, VolumeUp, VolumeDown, ToggleMute)
        for cls in (*classes, MicVolumeUp, MicVolumeDown, ToggleMicMute):
            handler = cls(ctx.platform)
            handlers[handler.id] = handler
        handlers[Delay.id] = Delay()
        for handler in handlers.values():
            ctx.register_action(handler)
        ctx.register_action(Sequence(handlers))
