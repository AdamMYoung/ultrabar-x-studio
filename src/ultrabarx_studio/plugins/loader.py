"""Discovers installed plugins through the ``ultrabarx_studio.plugins`` entry-point group."""

from __future__ import annotations

from importlib.metadata import entry_points

import structlog

from ultrabarx_studio.plugins.api.base import Plugin

ENTRY_POINT_GROUP = "ultrabarx_studio.plugins"
_log = structlog.get_logger(__name__)


def discover_plugins(group: str = ENTRY_POINT_GROUP) -> list[type[Plugin]]:
    """Import every advertised plugin class; one that fails to import is logged and skipped."""
    found: list[type[Plugin]] = []
    for entry in entry_points(group=group):
        try:
            candidate = entry.load()
        except Exception:
            _log.exception("plugin_import_failed", entry_point=entry.name)
            continue
        if isinstance(candidate, type) and issubclass(candidate, Plugin):
            found.append(candidate)
        else:
            _log.error("plugin_not_a_plugin", entry_point=entry.name)
    return found
