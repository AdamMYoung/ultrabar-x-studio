"""Home Assistant plugin: exposes entity control as an action."""

from __future__ import annotations

import asyncio
from typing import Any

from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.models import IntegrationStatus, ParamSpec, Resource
from ultrabarx_studio.plugins.api import Capability, Plugin, PluginContext, PluginManifest
from ultrabarx_studio.plugins.builtin.home_assistant.client import (
    Entity,
    HomeAssistantClient,
)
from ultrabarx_studio.plugins.builtin.home_assistant.stream import StateStream

_TOKEN_KEY = "token"  # noqa: S105 - secret *name*, not a secret


SERVICES = {"toggle": "Toggle", "turn_on": "Turn on", "turn_off": "Turn off"}


class CallService:
    """Call a Home Assistant service on an entity (bind it to a module gesture)."""

    id = "home_assistant.call_service"
    title = "Home Assistant: control entity"
    params = (
        ParamSpec("entity_id", "Entity", kind="choice"),
        ParamSpec(
            "service",
            "Do what",
            required=False,
            choices=tuple(SERVICES),
            default="toggle",
        ),
    )

    def __init__(self, plugin: HomeAssistantPlugin) -> None:
        """Bind to the plugin that owns the client."""
        self._plugin = plugin

    def label(self, param: str, value: str) -> str:
        """Plain words for the service."""
        return SERVICES.get(value, value) if param == "service" else value

    async def suggest(self, param: str) -> list[str]:
        """Offer the allowed entities for ``entity_id``."""
        return sorted(self._plugin.allowed()) if param == "entity_id" else []

    async def run(self, params: dict[str, str]) -> None:
        """Call ``params['service']`` on ``params['entity_id']`` if the entity is allowed."""
        entity_id = params.get("entity_id", "")
        self._plugin.require_allowed(entity_id)
        await self._plugin.client().call_service(entity_id, params.get("service", "toggle"))


class SetLevel:
    """Set a light's brightness or a cover's position."""

    id = "home_assistant.set_level"
    title = "Home Assistant: set brightness or position"
    params = (
        ParamSpec("entity_id", "Entity", kind="choice"),
        ParamSpec("percent", "Level (%)", kind="number", default="50"),
    )

    def __init__(self, plugin: HomeAssistantPlugin) -> None:
        """Bind to the plugin that owns the client."""
        self._plugin = plugin

    async def suggest(self, param: str) -> list[str]:
        """Offer the allowed entities for ``entity_id``."""
        return sorted(self._plugin.allowed()) if param == "entity_id" else []

    async def run(self, params: dict[str, str]) -> None:
        """Set the level on an allowed entity."""
        entity_id = params.get("entity_id", "")
        self._plugin.require_allowed(entity_id)
        try:
            percent = int(params.get("percent", ""))
        except ValueError:
            raise ActionError("Level must be a whole number.") from None
        await self._plugin.client().set_level(entity_id, percent)


class AdjustLevel:
    """Nudge brightness or position up or down (bind to a knob turn)."""

    id = "home_assistant.adjust_level"
    title = "Home Assistant: change brightness or position"
    params = (
        ParamSpec("entity_id", "Entity", kind="choice"),
        ParamSpec(
            "step",
            "Change (%, negative lowers)",
            kind="number",
            default="10",
            minimum=-100,
        ),
    )

    def __init__(self, plugin: HomeAssistantPlugin) -> None:
        """Bind to the plugin that owns the client."""
        self._plugin = plugin

    async def suggest(self, param: str) -> list[str]:
        """Offer the allowed entities for ``entity_id``."""
        return sorted(self._plugin.allowed()) if param == "entity_id" else []

    async def run(self, params: dict[str, str]) -> None:
        """Change the level of an allowed entity by ``step``."""
        entity_id = params.get("entity_id", "")
        self._plugin.require_allowed(entity_id)
        try:
            step = int(params.get("step", ""))
        except ValueError:
            raise ActionError("Step must be a whole number.") from None
        if not -100 <= step <= 100:
            raise ActionError("Step must be between -100 and 100.")
        await self._plugin.client().adjust_level(entity_id, step)


class HomeAssistantPlugin(Plugin):
    """Connects to Home Assistant using settings ``url`` and secret ``token``."""

    manifest = PluginManifest(
        id="home_assistant",
        name="Home Assistant",
        version="0.1.0",
        description="Control Home Assistant lights, switches and covers from your UltraBar X.",
        capabilities=frozenset({Capability.ACTIONS, Capability.NETWORK_LAN, Capability.SECRETS}),
    )

    setup_fields = (
        ParamSpec("url", "Address", help="For example http://homeassistant.local:8123"),
        ParamSpec("token", "Long-lived access token", secret=True),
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
        ctx.register_action(SetLevel(self))
        ctx.register_action(AdjustLevel(self))
        self._start_stream()

    def allowed(self) -> set[str]:
        """Entity ids the user allowed Studio to control (empty means none)."""
        raw = self._settings().get("allowed", [])
        return {str(i) for i in raw} if isinstance(raw, list) else set()

    def set_allowed(self, entity_ids: set[str] | list[str]) -> None:
        """Replace the allow-list."""
        self._settings().set("allowed", sorted(set(entity_ids)))

    def require_allowed(self, entity_id: str) -> None:
        """Raise ``ActionError`` unless ``entity_id`` is on the allow-list."""
        if entity_id not in self.allowed():
            raise ActionError(f"{entity_id or 'That entity'} is not in the allowed list.")

    async def search_entities(self, query: str = "") -> list[Entity]:
        """List entities whose id or name contains ``query`` (case-insensitive)."""
        needle = query.strip().lower()
        return [
            e
            for e in await self.client().entities()
            if not needle or needle in e.entity_id.lower() or needle in e.name.lower()
        ]

    def _settings(self) -> Any:
        if self._ctx is None:
            raise ActionError("Home Assistant plugin has not been started.")
        return self._ctx.settings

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

    def integration_status(self) -> IntegrationStatus:
        """Health in the shape every integration shares."""
        stream = self._stream
        return IntegrationStatus(
            configured=self._configuration() is not None,
            connected=bool(stream and stream.connected),
            needs_attention=bool(stream and stream.auth_rejected),
            message=stream.error if stream else "",
        )

    def configure_fields(self, values: dict[str, str]) -> None:
        """Save address and token from the setup form."""
        url, token = values.get("url", "").strip(), values.get("token", "").strip()
        if not url.startswith(("http://", "https://")) or not token:
            raise ActionError("Enter an http(s) address and an access token.")
        self.configure(url, token)

    async def test_connection(self) -> str:
        """Ask Home Assistant for its entities."""
        try:
            await self.client().entities()
        except Exception as exc:
            return str(exc) or type(exc).__name__
        return ""

    def disconnect_service(self) -> None:
        """Remove the saved address and token."""
        if self._ctx is None:
            raise ActionError("Home Assistant plugin has not been started.")
        self._ctx.settings.set("url", "")
        self._ctx.secrets.delete(_TOKEN_KEY)
        self._client = None
        self._start_stream(restart=True)

    async def resources(self, query: str = "") -> list[Resource]:
        """Entities offered for the allow-list."""
        return [Resource(e.entity_id, e.name) for e in await self.search_entities(query)]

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
