import keyring
import pytest
from keyring.backend import KeyringBackend

from ultrabarx_studio.infrastructure.paths import config_dir, data_dir
from ultrabarx_studio.infrastructure.storage.secrets import KeyringSecretStore
from ultrabarx_studio.infrastructure.storage.settings import JsonSettingsStore


def test_settings_round_trip_and_atomic_persist(tmp_path):
    path = tmp_path / "sub" / "settings.json"
    store = JsonSettingsStore(path)
    assert store.get("ns", "k", "dflt") == "dflt"
    store.set("ns", "k", {"a": 1})
    assert JsonSettingsStore(path).get("ns", "k") == {"a": 1}
    assert not list(path.parent.glob("*.tmp"))


@pytest.mark.parametrize("content", ["{not json", "[1, 2]"])
def test_corrupt_settings_are_treated_as_empty(tmp_path, content):
    path = tmp_path / "s.json"
    path.write_text(content)
    assert JsonSettingsStore(path).get("a", "b") is None


def test_write_failure_cleans_temp_file(tmp_path, monkeypatch):
    store = JsonSettingsStore(tmp_path / "s.json")

    def boom(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr("ultrabarx_studio.infrastructure.storage.settings.json.dump", boom)
    with pytest.raises(OSError, match="disk full"):
        store.set("a", "b", 1)
    assert not list(tmp_path.glob("*.tmp"))


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self):
        self.d = {}

    def get_password(self, service, username):
        return self.d.get((service, username))

    def set_password(self, service, username, password):
        self.d[(service, username)] = password

    def delete_password(self, service, username):
        from keyring.errors import PasswordDeleteError

        try:
            del self.d[(service, username)]
        except KeyError:
            raise PasswordDeleteError from None


@pytest.fixture
def memory_keyring():
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    yield
    keyring.set_keyring(previous)


@pytest.mark.usefixtures("memory_keyring")
def test_keyring_secret_store():
    store = KeyringSecretStore()
    store.set("ns", "k", "v")
    assert store.get("ns", "k") == "v"
    store.delete("ns", "k")
    store.delete("ns", "k")  # missing secret is fine
    assert store.get("ns", "k") is None


def test_paths_are_per_app():
    assert "ultrabarx-studio" in str(config_dir()) and "ultrabarx-studio" in str(data_dir())
