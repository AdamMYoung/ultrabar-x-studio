"""Conformance helpers third-party plugin authors run in their own CI."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from typing import Any

from ultrabarx_studio.domain.errors import PluginError
from ultrabarx_studio.plugins.api.base import Plugin
from ultrabarx_studio.plugins.api.manifest import API_VERSION, Capability

_ID = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*")


def check_plugin_conformance(plugin_cls: type[Plugin]) -> list[str]:
    """Return a list of problems with ``plugin_cls`` (empty means conformant)."""
    problems: list[str] = []
    manifest = getattr(plugin_cls, "manifest", None)
    if manifest is None:
        return ["Plugin has no `manifest` class attribute."]
    if not _ID.fullmatch(manifest.id):
        problems.append(f"Manifest id {manifest.id!r} must be lowercase dotted/underscored words.")
    if manifest.api_version != API_VERSION:
        problems.append(f"api_version {manifest.api_version} != host API_VERSION {API_VERSION}.")
    if not manifest.name.strip():
        problems.append("Manifest name is empty.")
    if not manifest.version.strip():
        problems.append("Manifest version is empty.")
    return problems


class _Memory:
    """Dict-backed settings/secrets for tests."""

    def __init__(self) -> None:
        self.data: dict[str, Any] = {}

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value

    def delete(self, key: str) -> None:
        self.data.pop(key, None)


class _Bus:
    def __init__(self) -> None:
        self.published: list[Any] = []
        self._handlers: list[tuple[type, Callable[[Any], Any]]] = []

    def subscribe(self, event_type: type, handler: Callable[[Any], Any]) -> Callable[[], None]:
        entry = (event_type, handler)
        self._handlers.append(entry)
        return lambda: self._handlers.remove(entry) if entry in self._handlers else None

    async def publish(self, event: Any) -> None:
        self.published.append(event)
        for event_type, handler in list(self._handlers):
            if isinstance(event, event_type):
                result = handler(event)
                if hasattr(result, "__await__"):
                    await result


class FakeContext:
    """A ``PluginContext`` for unit tests: enforces capabilities and records registrations."""

    def __init__(self, capabilities: Iterable[Capability] = ()) -> None:
        """Grant ``capabilities``; touching anything else raises ``PluginError``."""
        self.granted = frozenset(capabilities)
        self.settings = _Memory()
        self._secrets = _Memory()
        self.bus = _Bus()
        self.actions: list[Any] = []
        self.metric_sources: list[Any] = []
        self.platform_calls: list[str] = []

    def _require(self, capability: Capability) -> None:
        if capability not in self.granted:
            raise PluginError(f"capability {capability.value!r} not declared")

    @property
    def secrets(self) -> _Memory:
        """In-memory secrets (needs ``SECRETS``)."""
        self._require(Capability.SECRETS)
        return self._secrets

    def register_action(self, action: Any) -> None:
        """Record an action (needs ``ACTIONS``)."""
        self._require(Capability.ACTIONS)
        self.actions.append(action)

    def register_metric_source(self, source: Any) -> None:
        """Record a metric source (needs ``METRICS``)."""
        self._require(Capability.METRICS)
        self.metric_sources.append(source)


async def run_plugin(plugin_cls: type[Plugin]) -> FakeContext:
    """Start ``plugin_cls`` with a fake context holding exactly its declared capabilities."""
    ctx = FakeContext(plugin_cls.manifest.capabilities)
    plugin = plugin_cls()
    await plugin.start(ctx)  # ty: ignore[invalid-argument-type]
    await plugin.stop()
    return ctx
