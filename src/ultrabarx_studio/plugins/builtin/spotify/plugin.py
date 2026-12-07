"""Spotify through the desktop app: no account sign-in and nothing sent over the network."""

from __future__ import annotations

from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.models import MetricSample, NowPlaying, ParamSpec
from ultrabarx_studio.domain.ports import PlatformServices
from ultrabarx_studio.plugins.api import Capability, Plugin, PluginContext, PluginManifest

PLAYER = "spotify"
DEFAULT_STEP = 5


class Command:
    """Play/pause, next or previous."""

    def __init__(self, platform: PlatformServices, command: str, title: str) -> None:
        """One action per player command."""
        self.id = f"{PLAYER}.{command}"
        self.title = title
        self._platform = platform
        self._command = command

    async def run(self, params: dict[str, str]) -> None:
        """Send the command."""
        await self._platform.media_command(PLAYER, self._command)


class Volume:
    """Spotify's own volume, one step up or down."""

    params = (
        ParamSpec(
            "step",
            "Step (%)",
            required=False,
            kind="number",
            default=str(DEFAULT_STEP),
            minimum=1,
        ),
    )

    def __init__(self, platform: PlatformServices, direction: int) -> None:
        """``direction`` is 1 for up and -1 for down."""
        way = "up" if direction > 0 else "down"
        self.id = f"{PLAYER}.volume_{way}"
        self.title = f"Spotify: volume {way}"
        self._platform = platform
        self._direction = direction

    async def run(self, params: dict[str, str]) -> None:
        """Change the volume."""
        try:
            step = int(params.get("step") or DEFAULT_STEP)
        except ValueError:
            raise ActionError("The step must be a whole number.") from None
        if not 1 <= step <= 100:
            raise ActionError("The step must be between 1 and 100.")
        await self._platform.media_change_volume(PLAYER, self._direction * step)


def describe_track(now: NowPlaying | None) -> str:
    """The words shown for the now-playing reading."""
    if now is None:
        return "Not running"
    if not now.title:
        return "Nothing playing"
    track = f"{now.title} — {now.artist}" if now.artist else now.title
    return track if now.playing else f"Paused: {track}"


class NowPlayingSource:
    """The current track as a reading for the bar and the Monitor page."""

    id = PLAYER

    def __init__(self, platform: PlatformServices) -> None:
        """Bind to the OS services."""
        self._platform = platform

    async def sample(self) -> list[MetricSample]:
        """One reading, or none where the player cannot be asked."""
        try:
            now = await self._platform.now_playing(PLAYER)
        except ActionError:
            return []
        playing = float(now is not None and now.playing)
        return [
            MetricSample(
                "spotify.now_playing",
                playing,
                name="Spotify: now playing",
                text=describe_track(now),
            )
        ]


class SpotifyPlugin(Plugin):
    """Contributes Spotify actions and the now-playing reading."""

    manifest = PluginManifest(
        id="spotify",
        name="Spotify",
        version="0.1.0",
        description="Control the Spotify app on this computer and show what is playing.",
        capabilities=frozenset({Capability.ACTIONS, Capability.METRICS, Capability.PLATFORM}),
    )

    async def start(self, ctx: PluginContext) -> None:
        """Register the actions and the reading."""
        for command, title in (
            ("play_pause", "Spotify: play / pause"),
            ("next", "Spotify: next track"),
            ("previous", "Spotify: previous track"),
        ):
            ctx.register_action(Command(ctx.platform, command, title))
        for direction in (1, -1):
            ctx.register_action(Volume(ctx.platform, direction))
        ctx.register_metric_source(NowPlayingSource(ctx.platform))
