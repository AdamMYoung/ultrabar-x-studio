"""JSON settings file with atomic writes."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

#: Current on-disk layout: ``{"version": 2, "data": {namespace: {key: value}}}``.
#: Version 1 (legacy) stored the namespaces at the top level.
SCHEMA_VERSION = 2


class JsonSettingsStore:
    """Namespaced settings persisted to one JSON file."""

    def __init__(self, path: Path) -> None:
        """Load ``path`` if it exists; a corrupt file is treated as empty."""
        self._path = path
        self._data: dict[str, dict[str, object]] = {}
        if path.exists():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    self._data = self._migrate(loaded)
            except (OSError, ValueError):
                self._data = {}

    @staticmethod
    def _migrate(loaded: dict[str, object]) -> dict[str, dict[str, object]]:
        """Upgrade any older layout to the current in-memory shape."""
        if loaded.get("version") == SCHEMA_VERSION and isinstance(loaded.get("data"), dict):
            return loaded["data"]  # type: ignore[return-value]
        return {k: v for k, v in loaded.items() if isinstance(v, dict)}

    def get(self, namespace: str, key: str, default: object = None) -> object:
        """Read a value."""
        return self._data.get(namespace, {}).get(key, default)

    def set(self, namespace: str, key: str, value: object) -> None:
        """Write a value and persist atomically."""
        self._data.setdefault(namespace, {})[key] = value
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self._path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(
                    {"version": SCHEMA_VERSION, "data": self._data},
                    handle,
                    indent=2,
                    sort_keys=True,
                )
            Path(tmp).replace(self._path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
