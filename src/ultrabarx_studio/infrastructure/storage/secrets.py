"""Secret storage in the operating system keychain."""

from __future__ import annotations

import keyring
from keyring.errors import PasswordDeleteError

_SERVICE = "ultrabarx-studio"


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
