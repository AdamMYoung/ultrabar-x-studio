"""Minimal async client for Home Assistant's documented REST API."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import httpx

from ultrabarx_studio.domain.errors import ActionError

_ENTITY = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+")
_SERVICE = re.compile(r"[a-z0-9_]+")
COVER_SET_POSITION = 4  # Home Assistant CoverEntityFeature.SET_POSITION
CONTROLLABLE_DOMAINS = {
    "light": {"turn_on", "turn_off", "toggle"},
    "switch": {"turn_on", "turn_off", "toggle"},
    "cover": {"open_cover", "close_cover", "toggle", "set_cover_position"},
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

    async def entity(self, entity_id: str) -> Entity:
        """Read one entity's current state and attributes."""
        if not _ENTITY.fullmatch(entity_id):
            raise ActionError("Invalid entity name.")
        response = await self._http.get(
            f"{self._base}/api/states/{entity_id}", headers=self._headers
        )
        response.raise_for_status()
        row = response.json()
        attrs = row.get("attributes", {})
        return Entity(row["entity_id"], row["state"], attrs.get("friendly_name", entity_id), attrs)

    async def set_level(self, entity_id: str, percent: int) -> None:
        """Set a light's brightness or a cover's position (0-100), if the entity supports it."""
        if not 0 <= percent <= 100:
            raise ActionError("Level must be between 0 and 100.")
        entity = await self.entity(entity_id)
        if entity.domain == "light":
            modes = entity.attributes.get("supported_color_modes") or []
            if not set(modes) - {"onoff"}:
                raise ActionError(f"{entity_id} cannot be dimmed.")
            await self.call_service(entity_id, "turn_on", {"brightness_pct": percent})
        elif entity.domain == "cover":
            features = entity.attributes.get("supported_features") or 0
            if not isinstance(features, int) or not features & COVER_SET_POSITION:
                raise ActionError(f"{entity_id} does not support setting a position.")
            await self.call_service(entity_id, "set_cover_position", {"position": percent})
        else:
            raise ActionError(f"{entity.domain} entities have no level.")

    async def adjust_level(self, entity_id: str, step: int) -> None:
        """Change a light's brightness or a cover's position by ``step`` percentage points."""
        entity = await self.entity(entity_id)
        if entity.domain == "light":
            raw = entity.attributes.get("brightness")
            current = round(raw / 255 * 100) if isinstance(raw, int | float) else 0
        elif entity.domain == "cover":
            raw = entity.attributes.get("current_position")
            current = int(raw) if isinstance(raw, int | float) else 0
        else:
            raise ActionError(f"{entity.domain} entities have no level.")
        await self.set_level(entity_id, max(0, min(100, current + step)))

    async def call_service(
        self, entity_id: str, service: str, data: dict[str, object] | None = None
    ) -> None:
        """Call ``service`` on ``entity_id`` if its domain supports that service."""
        if not _ENTITY.fullmatch(entity_id) or not _SERVICE.fullmatch(service):
            raise ActionError("Invalid entity or service name.")
        domain = entity_id.split(".", 1)[0]
        if service not in CONTROLLABLE_DOMAINS.get(domain, set()):
            raise ActionError(f"{domain}.{service} is not a supported control.")
        response = await self._http.post(
            f"{self._base}/api/services/{domain}/{service}",
            headers=self._headers,
            json={"entity_id": entity_id, **(data or {})},
        )
        response.raise_for_status()

    async def aclose(self) -> None:
        """Close the HTTP client."""
        await self._http.aclose()
