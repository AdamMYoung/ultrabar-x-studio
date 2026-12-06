"""Conformance helpers third-party plugin authors run in their own CI."""

from __future__ import annotations

import re

from ultrabarx_studio.plugins.api.base import Plugin
from ultrabarx_studio.plugins.api.manifest import API_VERSION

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
