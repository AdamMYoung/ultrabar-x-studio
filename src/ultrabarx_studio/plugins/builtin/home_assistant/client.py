"""Minimal async client for Home Assistant's documented REST API."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import httpx

from ultrabarx_studio.domain.errors import ActionError

_ENTITY = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+")
_SERVICE = re.compile(r"[a-z0-9_]+")
CONTROLLABLE_DOMAINS = {
    "light": {"turn_on", "turn_off", "toggle"},
    "switch": {"turn_on", "turn_off", "toggle"},
    "cover": {"open_cover", "close_cover", "toggle"},
    "scene": {"turn_on"},
    "script": {"turn_on"},
}


@dataclass(frozen=True, slots=True)
class Entity:
    """One Home Assistant entity state."""

    entity_id: str
    state: str
    name: str
    attributes: dict[str, object] = field(default_factory=dict)

    @property
    def domain(self) -> str:
        """The part of the id before the dot."""
        return self.entity_id.split(".", 1)[0]


class HomeAssistantClient:
    """Reads entity states and calls services with a long-lived access token."""

    def __init__(self, base_url: str, token: str, http: httpx.AsyncClient | None = None) -> None:
        """Create a client; pass ``http`` to inject a transport in tests."""
        self._http = http or httpx.AsyncClient(timeout=5.0)
        self._base = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {token}"}

    async def entities(self) -> list[Entity]:
        """List every entity."""
        response = await self._http.get(f"{self._base}/api/states", headers=self._headers)
        response.raise_for_status()
        return [
            Entity(
                row["entity_id"],
                row["state"],
                row.get("attributes", {}).get("friendly_name", row["entity_id"]),
                row.get("attributes", {}),
            )
            for row in response.json()
        ]

    async def call_service(self, entity_id: str, service: str) -> None:
        """Call ``service`` on ``entity_id`` if its domain supports that service."""
        if not _ENTITY.fullmatch(entity_id) or not _SERVICE.fullmatch(service):
            raise ActionError("Invalid entity or service name.")
        domain = entity_id.split(".", 1)[0]
        if service not in CONTROLLABLE_DOMAINS.get(domain, set()):
            raise ActionError(f"{domain}.{service} is not a supported control.")
        response = await self._http.post(
            f"{self._base}/api/services/{domain}/{service}",
            headers=self._headers,
            json={"entity_id": entity_id},
        )
        response.raise_for_status()

    async def aclose(self) -> None:
        """Close the HTTP client."""
        await self._http.aclose()
