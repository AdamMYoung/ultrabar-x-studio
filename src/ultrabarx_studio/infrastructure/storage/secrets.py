"""Secret storage in the operating system keychain."""

from __future__ import annotations

import json
import os
from pathlib import Path

import keyring
import structlog
from keyring.errors import PasswordDeleteError

_SERVICE = "ultrabarx-studio"
_log = structlog.get_logger(__name__)


class KeyringSecretStore:
    """Secret Service (Linux), Keychain (macOS) or Credential Locker (Windows)."""

    def get(self, namespace: str, key: str) -> str | None:
        """Read a secret."""
        return keyring.get_password(_SERVICE, f"{namespace}/{key}")

    def set(self, namespace: str, key: str, value: str) -> None:
        """Store a secret."""
        keyring.set_password(_SERVICE, f"{namespace}/{key}", value)

    def delete(self, namespace: str, key: str) -> None:
        """Remove a secret if present."""
        try:
            keyring.delete_password(_SERVICE, f"{namespace}/{key}")
        except PasswordDeleteError:
            return


class FileSecretStore:
    """Fallback for systems without a keychain (e.g. headless Linux): a 0600 JSON file.

    Secrets are stored unencrypted, so a warning is logged on first use.
    """

    def __init__(self, path: Path) -> None:
        """Use ``path`` as the backing file."""
        self._path = path
        self._warned = False

    def _load(self) -> dict[str, str]:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _save(self, data: dict[str, str]) -> None:
        if not self._warned:
            _log.warning("secrets_stored_unencrypted", path=str(self._path))
            self._warned = True
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self._path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        self._path.chmod(0o600)

    def get(self, namespace: str, key: str) -> str | None:
        """Read a secret."""
        return self._load().get(f"{namespace}/{key}")

    def set(self, namespace: str, key: str, value: str) -> None:
        """Store a secret."""
        data = self._load()
        data[f"{namespace}/{key}"] = value
        self._save(data)

    def delete(self, namespace: str, key: str) -> None:
        """Remove a secret if present."""
        data = self._load()
        if data.pop(f"{namespace}/{key}", None) is not None:
            self._save(data)


def keyring_available() -> bool:
    """True when the active keyring backend can actually store secrets."""
    from keyring.backends import fail

    return not isinstance(keyring.get_keyring(), fail.Keyring)


def default_secret_store(fallback_path: Path) -> KeyringSecretStore | FileSecretStore:
    """Prefer the OS keychain; fall back to a 0600 file when none exists."""
    return KeyringSecretStore() if keyring_available() else FileSecretStore(fallback_path)
