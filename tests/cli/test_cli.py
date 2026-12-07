import pytest
from typer.testing import CliRunner

from ultrabarx_studio.app import build_studio as real_build
from ultrabarx_studio.cli.main import app
from ultrabarx_studio.domain.errors import TransportError
from ultrabarx_studio.domain.models import DeviceInfo, InstallChannel, ReleaseInfo
from ultrabarx_studio.infrastructure.storage.settings import JsonSettingsStore

runner = CliRunner()


def test_version():
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0 and result.stdout.strip()


def test_discover_lists_mock_device(tmp_path, monkeypatch):
    monkeypatch.setattr("ultrabarx_studio.app.config_dir", lambda: tmp_path)
    result = runner.invoke(app, ["discover", "--demo"])
    assert result.exit_code == 0 and "MOCK0001" in result.stdout


def test_plugins_and_metrics(tmp_path, monkeypatch):
    monkeypatch.setattr("ultrabarx_studio.app.config_dir", lambda: tmp_path)
    plugins = runner.invoke(app, ["plugins"])
    assert "ok\tsystem_metrics" in plugins.stdout
    metrics = runner.invoke(app, ["metrics"])
    assert "cpu.usage" in metrics.stdout and "CPU usage" in metrics.stdout


def test_plugins_reports_failures(tmp_path, monkeypatch):
    monkeypatch.setattr("ultrabarx_studio.app.config_dir", lambda: tmp_path)
    from ultrabarx_studio.plugins.api import Plugin, PluginManifest

    class Old(Plugin):
        manifest = PluginManifest("old", "Old", "1", api_version=99)

        async def start(self, ctx):
            return None

    monkeypatch.setattr("ultrabarx_studio.app.discover_plugins", lambda: [Old])
    assert "failed\told" in runner.invoke(app, ["plugins"]).stdout


class FakeSource:
    versions: tuple[str, ...] = ()
    error: Exception | None = None

    async def releases(self):
        if self.error:
            raise self.error
        return [ReleaseInfo(v, url="https://example/r") for v in self.versions]


@pytest.fixture
def fake_updates(tmp_path, monkeypatch):
    source = FakeSource()
    store = JsonSettingsStore(tmp_path / "s.json")

    def build(**kwargs):
        return real_build(
            settings=store,
            secrets=object(),
            plugin_classes=[],
            update_source=source,
            channel=fake_updates_channel[0],
        )

    fake_updates_channel = [InstallChannel.PYPI]
    monkeypatch.setattr("ultrabarx_studio.cli.main.build_studio", build)
    return source, fake_updates_channel, store


def test_update_command(fake_updates):
    source, channel, store = fake_updates
    assert "is up to date" in runner.invoke(app, ["update"]).output
    source.versions = ("999.0.0",)
    out = runner.invoke(app, ["update", "--check"]).output
    assert "999.0.0 is available" in out and "uv tool upgrade" in out and "example/r" in out
    assert "off" in runner.invoke(app, ["update", "--no-auto"]).output
    assert store.get("updates", "check") is False
    both = runner.invoke(app, ["update", "--auto", "--check"]).output
    assert "on." in both and "999.0.0" in both
    source.error = RuntimeError("offline")
    failed = runner.invoke(app, ["update"])
    assert failed.exit_code == 1 and "offline" in failed.output
    channel[0] = InstallChannel.DEV
    assert "development checkout" in runner.invoke(app, ["update"]).output


def test_discovered_third_party_plugin_must_be_enabled_first(tmp_path, monkeypatch):
    from ultrabarx_studio.plugins.api import Capability, Plugin, PluginManifest

    class Third(Plugin):
        manifest = PluginManifest(
            id="third", name="Third", version="1", capabilities=frozenset({Capability.METRICS})
        )

        async def start(self, ctx):
            pass

    monkeypatch.setattr("ultrabarx_studio.app.config_dir", lambda: tmp_path)
    monkeypatch.setattr("ultrabarx_studio.app.discover_plugins", lambda: [Third])
    assert "failed\tthird\twaiting" in runner.invoke(app, ["plugins"]).stdout
    assert runner.invoke(app, ["plugin", "enable", "nope"]).exit_code == 1
    refused = runner.invoke(app, ["plugin", "enable", "third"], input="n\n")
    assert refused.exit_code == 1 and "asks for: metrics" in refused.stdout
    assert "failed\tthird" in runner.invoke(app, ["plugins"]).stdout
    assert runner.invoke(app, ["plugin", "enable", "third", "--yes"]).exit_code == 0
    assert "ok\tthird" in runner.invoke(app, ["plugins"]).stdout
    runner.invoke(app, ["plugin", "disable", "third"])
    assert "failed\tthird\tdisabled" in runner.invoke(app, ["plugins"]).stdout


def test_discover_on_the_network(monkeypatch):
    class Fake:
        def __init__(self, result):
            self.result = result

        async def discover(self, timeout=3.0):
            if isinstance(self.result, Exception):
                raise self.result
            return self.result

    def run(result):
        monkeypatch.setattr("ultrabarx_studio.cli.main.network_discovery", lambda: Fake(result))
        return runner.invoke(app, ["discover"])

    found = run([DeviceInfo("S1", "192.168.1.20", version="1.0")])
    assert found.exit_code == 0 and "S1\t192.168.1.20\tCoreBAR\t1.0" in found.output
    assert "No Core answered." in run([]).output
    failed = run(TransportError("Could not search the network: denied"))
    assert failed.exit_code == 1 and "denied" in failed.output
