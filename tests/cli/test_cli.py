from typer.testing import CliRunner

from ultrabarx_studio.cli.main import app

runner = CliRunner()


def test_version():
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0 and result.stdout.strip()


def test_discover_lists_mock_device(tmp_path, monkeypatch):
    monkeypatch.setattr("ultrabarx_studio.app.config_dir", lambda: tmp_path)
    result = runner.invoke(app, ["discover"])
    assert result.exit_code == 0 and "MOCK0001" in result.stdout


def test_plugins_and_metrics(tmp_path, monkeypatch):
    monkeypatch.setattr("ultrabarx_studio.app.config_dir", lambda: tmp_path)
    plugins = runner.invoke(app, ["plugins"])
    assert "ok\tsystem_metrics" in plugins.stdout
    metrics = runner.invoke(app, ["metrics"])
    assert "cpu.usage" in metrics.stdout


def test_plugins_reports_failures(tmp_path, monkeypatch):
    monkeypatch.setattr("ultrabarx_studio.app.config_dir", lambda: tmp_path)
    from ultrabarx_studio.plugins.api import Plugin, PluginManifest

    class Old(Plugin):
        manifest = PluginManifest("old", "Old", "1", api_version=99)

        async def start(self, ctx):
            return None

    monkeypatch.setattr("ultrabarx_studio.app.discover_plugins", lambda: [Old])
    assert "failed\told" in runner.invoke(app, ["plugins"]).stdout
