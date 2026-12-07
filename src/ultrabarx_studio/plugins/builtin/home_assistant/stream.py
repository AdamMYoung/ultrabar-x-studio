"""Live entity states from Home Assistant's WebSocket API with automatic reconnect."""

from __future__ import annotations

import asyncio
import contextlib
import json
import ssl
from collections.abc import Awaitable, Callable
from typing import Any

import structlog
import websockets

from ultrabarx_studio.domain.errors import ActionError

_log = structlog.get_logger(__name__)
StateCallback = Callable[[str, str], Awaitable[None] | None]
DEFAULT_BACKOFF = (1.0, 2.0, 5.0, 15.0, 30.0)


def websocket_url(base_url: str) -> str:
    """Turn ``http(s)://host:8123`` into the ``ws(s)://.../api/websocket`` endpoint."""
    base = base_url.rstrip("/")
    scheme = "wss" if base.startswith("https://") else "ws"
    host = base.split("://", 1)[-1]
    return f"{scheme}://{host}/api/websocket"


def ssl_context(verify: bool = True) -> ssl.SSLContext:
    """TLS context; ``verify=False`` is for self-signed LAN installs and must be opt-in."""
    context = ssl.create_default_context()
    if not verify:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    return context


class AuthRejectedError(ActionError):
    """Home Assistant refused the access token; retrying will not help."""


class StateStream:
    """Keeps ``states`` current from ``state_changed`` events, reconnecting with backoff."""

    def __init__(
        self,
        url: str,
        token: str,
        on_change: StateCallback | None = None,
        *,
        backoff: tuple[float, ...] = DEFAULT_BACKOFF,
        verify_tls: bool = True,
    ) -> None:
        """Create a stream for ``url`` (the base ``http(s)`` address) using ``token``."""
        self._ws_url = websocket_url(url)
        self._token = token
        self._on_change = on_change
        self._backoff = backoff
        self._verify_tls = verify_tls
        self.states: dict[str, str] = {}
        self.connected = False
        self.error = ""
        self.auth_rejected = False
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        """Begin streaming in the background."""
        if self._task is None:
            self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        """Stop streaming and close the socket."""
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        self.connected = False

    async def _run(self) -> None:
        attempt = 0
        while True:
            try:
                await self._session()
                attempt = 0
            except AuthRejectedError as exc:
                self.error = str(exc)
                self.auth_rejected = True
                self.connected = False
                return
            except (OSError, websockets.WebSocketException, ValueError) as exc:
                self.error = str(exc) or type(exc).__name__
                _log.warning("ha_stream_dropped", error=self.error)
            self.connected = False
            await asyncio.sleep(self._backoff[min(attempt, len(self._backoff) - 1)])
            attempt += 1

    async def _session(self) -> None:
        tls = ssl_context(self._verify_tls) if self._ws_url.startswith("wss") else None
        async with websockets.connect(self._ws_url, ssl=tls) as ws:
            await self._authenticate(ws)
            await ws.send(json.dumps({"id": 1, "type": "get_states"}))
            await ws.send(
                json.dumps({"id": 2, "type": "subscribe_events", "event_type": "state_changed"})
            )
            self.connected = True
            self.error = ""
            async for raw in ws:
                await self._handle(json.loads(raw))

    async def _authenticate(self, ws: Any) -> None:
        first = json.loads(await ws.recv())
        if first.get("type") != "auth_required":
            raise ValueError("unexpected greeting from Home Assistant")
        await ws.send(json.dumps({"type": "auth", "access_token": self._token}))
        reply = json.loads(await ws.recv())
        if reply.get("type") == "auth_invalid":
            raise AuthRejectedError("Home Assistant rejected the access token.")
        if reply.get("type") != "auth_ok":
            raise ValueError("authentication failed")

    async def _handle(self, message: dict[str, Any]) -> None:
        if message.get("id") == 1 and message.get("type") == "result":
            for row in message.get("result") or []:
                self.states[row["entity_id"]] = row["state"]
            return
        if message.get("type") != "event":
            return
        data = message.get("event", {}).get("data", {})
        entity_id, new = data.get("entity_id"), data.get("new_state")
        if not entity_id:
            return
        if new is None:
            self.states.pop(entity_id, None)
            return
        self.states[entity_id] = new["state"]
        if self._on_change is not None:
            result = self._on_change(entity_id, new["state"])
            if asyncio.iscoroutine(result):
                await result
