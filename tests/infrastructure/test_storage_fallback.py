import json
import os
import stat

import keyring
from keyring.backend import KeyringBackend
from keyring.backends import fail

from ultrabarx_studio.infrastructure.storage.secrets import (
    FileSecretStore,
    KeyringSecretStore,
    default_secret_store,
    keyring_available,
)
from ultrabarx_studio.infrastructure.storage.settings import SCHEMA_VERSION, JsonSettingsStore


class MemoryKeyring(KeyringBackend):
    priority = 1

    def get_password(self, service, username):
        return None

    def set_password(self, service, username, password):
        return None

    def delete_password(self, service, username):
        return None


def test_legacy_flat_settings_file_migrates_and_is_rewritten_versioned(tmp_path):
    path = tmp_path / "s.json"
    path.write_text(json.dumps({"bindings": {"k": 1}}))
    store = JsonSettingsStore(path)
    assert store.get("bindings", "k") == 1
    store.set("bindings", "j", 2)
    on_disk = json.loads(path.read_text())
    assert on_disk["version"] == SCHEMA_VERSION
    assert on_disk["data"]["bindings"] == {"k": 1, "j": 2}
    assert JsonSettingsStore(path).get("bindings", "j") == 2


def test_file_secret_store_round_trip_with_0600(tmp_path):
    store = FileSecretStore(tmp_path / "d" / "secrets.json")
    assert store.get("ha", "token") is None
    store.set("ha", "token", "abc")
    assert store.get("ha", "token") == "abc"
    if os.name == "posix":  # Windows has no mode bits; the profile folder's ACL applies there
        assert stat.S_IMODE((tmp_path / "d" / "secrets.json").stat().st_mode) == 0o600
    store.delete("ha", "token")
    store.delete("ha", "token")
    assert store.get("ha", "token") is None


def test_file_secret_store_ignores_corrupt_file(tmp_path):
    path = tmp_path / "s.json"
    path.write_text("[1]")
    assert FileSecretStore(path).get("a", "b") is None


def test_headless_without_keyring_falls_back_to_file(tmp_path):
    previous = keyring.get_keyring()
    keyring.set_keyring(fail.Keyring())
    try:
        assert not keyring_available()
        assert isinstance(default_secret_store(tmp_path / "s.json"), FileSecretStore)
    finally:
        keyring.set_keyring(previous)


def test_keyring_used_when_available(tmp_path):
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    try:
        assert isinstance(default_secret_store(tmp_path / "s.json"), KeyringSecretStore)
    finally:
        keyring.set_keyring(previous)
