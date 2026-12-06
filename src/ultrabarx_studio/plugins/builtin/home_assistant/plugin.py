"""Home Assistant plugin: exposes entity control as an action."""

from __future__ import annotations

import asyncio

from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.models import ParamSpec
from ultrabarx_studio.plugins.api import Capability, Plugin, PluginContext, PluginManifest
from ultrabarx_studio.plugins.builtin.home_assistant.client import HomeAssistantClient
from ultrabarx_studio.plugins.builtin.home_assistant.stream import StateStream

_TOKEN_KEY = "token"  # noqa: S105 - secret *name*, not a secret


class CallService:
    """Call a Home Assistant service on an entity (bind it to a module gesture)."""

    id = "home_assistant.call_service"
    title = "Home Assistant: control entity"
    params = (
        ParamSpec("entity_id", "Entity"),
        ParamSpec("service", "Service", required=False, choices=("toggle", "turn_on", "turn_off")),
    )

    def __init__(self, plugin: HomeAssistantPlugin) -> None:
        """Bind to the plugin that owns the client."""
        self._plugin = plugin

    async def run(self, params: dict[str, str]) -> None:
        """Call ``params['service']`` on ``params['entity_id']``."""
        client = self._plugin.client()
        await client.call_service(params.get("entity_id", ""), params.get("service", "toggle"))


class HomeAssistantPlugin(Plugin):
    """Connects to Home Assistant using settings ``url`` and secret ``token``."""

    manifest = PluginManifest(
        id="home_assistant",
        name="Home Assistant",
        version="0.1.0",
        description="Control Home Assistant lights, switches and covers from your UltraBar X.",
        capabilities=frozenset({Capability.ACTIONS, Capability.NETWORK_LAN, Capability.SECRETS}),
    )

    def __init__(self) -> None:
        """Create an unconfigured plugin."""
        self._ctx: PluginContext | None = None
        self._client: HomeAssistantClient | None = None
        self._stream: StateStream | None = None

    async def start(self, ctx: PluginContext) -> None:
        """Register the action and, if already configured, begin streaming live states."""
        self._ctx = ctx
        ctx.register_action(CallService(self))
        self._start_stream()

    def configure(self, url: str, token: str, *, verify_tls: bool = True) -> None:
        """Save connection details (token goes to the secret store) and (re)connect."""
        if self._ctx is None:
            raise ActionError("Home Assistant plugin has not been started.")
        self._ctx.settings.set("url", url)
        self._ctx.settings.set("verify_tls", verify_tls)
        self._ctx.secrets.set(_TOKEN_KEY, token)
        self._client = None
        self._start_stream(restart=True)

    def status(self) -> dict[str, object]:
        """Connection state for UIs: configured, connected, last error, entity count."""
        stream = self._stream
        return {
            "configured": self._configuration() is not None,
            "connected": bool(stream and stream.connected),
            "error": stream.error if stream else "",
            "entities": len(stream.states) if stream else 0,
        }

    def states(self) -> dict[str, str]:
        """Latest known entity states (empty until connected)."""
        return dict(self._stream.states) if self._stream else {}

    def _configuration(self) -> tuple[str, str] | None:
        if self._ctx is None:
            return None
        url = self._ctx.settings.get("url")
        token = self._ctx.secrets.get(_TOKEN_KEY)
        return (url, token) if isinstance(url, str) and url and token else None

    def _start_stream(self, *, restart: bool = False) -> None:
        if restart and self._stream is not None:
            asyncio.ensure_future(self._stream.stop())  # noqa: RUF006 - fire and forget
            self._stream = None
        config = self._configuration()
        if config is None or self._stream is not None or self._ctx is None:
            return
        verify = self._ctx.settings.get("verify_tls", True) is not False
        self._stream = StateStream(*config, verify_tls=verify)
        self._stream.start()

    def client(self) -> HomeAssistantClient:
        """Build (once) the client from stored settings or raise ``ActionError``."""
        if self._client is None:
            if self._ctx is None:
                raise ActionError("Home Assistant plugin has not been started.")
            url = self._ctx.settings.get("url")
            token = self._ctx.secrets.get(_TOKEN_KEY)
            if not isinstance(url, str) or not url or not token:
                raise ActionError("Home Assistant is not configured (set url and token).")
            self._client = HomeAssistantClient(url, token)
        return self._client

    async def stop(self) -> None:
        """Stop streaming and close the HTTP client."""
        if self._stream is not None:
            await self._stream.stop()
            self._stream = None
        if self._client is not None:
            await self._client.aclose()
            self._client = None
