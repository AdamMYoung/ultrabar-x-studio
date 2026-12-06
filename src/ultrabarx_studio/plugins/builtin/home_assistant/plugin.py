"""Home Assistant plugin: exposes entity control as an action."""

from __future__ import annotations

from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.models import ParamSpec
from ultrabarx_studio.plugins.api import Capability, Plugin, PluginContext, PluginManifest
from ultrabarx_studio.plugins.builtin.home_assistant.client import HomeAssistantClient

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

    async def start(self, ctx: PluginContext) -> None:
        """Register the action; the client is created lazily from settings."""
        self._ctx = ctx
        ctx.register_action(CallService(self))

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
        """Close the HTTP client."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None
