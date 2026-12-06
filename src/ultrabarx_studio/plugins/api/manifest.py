"""Plugin manifest and the capabilities a plugin may request."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

API_VERSION = 1
"""Major version of the plugin API. A plugin built for another major is refused."""


class Capability(StrEnum):
    """Permissions a plugin declares up front; the host enforces them."""

    METRICS = "metrics"
    ACTIONS = "actions"
    DEVICE_READ = "device:read"
    DEVICE_CONTROL = "device:control"
    NETWORK_LAN = "network:lan"
    SECRETS = "secrets"
    PLATFORM = "platform"


@dataclass(frozen=True, slots=True)
class PluginManifest:
    """Static description of a plugin."""

    id: str
    name: str
    version: str
    api_version: int = API_VERSION
    description: str = ""
    capabilities: frozenset[Capability] = field(default_factory=frozenset)
    author: str = ""
    homepage: str = ""
    min_studio_version: str = ""
    """Informational for now: the oldest Studio release the plugin is tested with."""
