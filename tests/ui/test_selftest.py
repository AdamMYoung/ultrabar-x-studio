import runpy
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.ui import selftest

SPEC_ENTRY = Path(__file__).parents[2] / "src" / "ultrabarx_studio" / "ui" / "main.py"


def test_self_test_passes_on_a_working_installation(qapp, secrets, platform, capsys):
    def build(**kwargs):
        return build_studio(secrets=secrets, platform=platform, **kwargs)

    assert selftest.main(build=build) == 0
    assert "self-test passed" in capsys.readouterr().out


def test_self_test_reports_missing_plugins(qapp, secrets, platform, capsys, tmp_path):
    report = tmp_path / "report.txt"

    def build(**kwargs):
        return build_studio(secrets=secrets, platform=platform, plugin_classes=[], **kwargs)

    assert selftest.main(report, build) == 1
    assert "built-in plugin pc_actions did not start: not found" in capsys.readouterr().err
    assert report.read_text().endswith("self-test failed\n")


def test_entry_script_runs_the_self_test_when_executed(monkeypatch):
    """PyInstaller executes ui/main.py as a script, so it must do something as ``__main__``."""
    seen = []
    monkeypatch.setattr("sys.argv", ["studio", "--self-test", "report.txt"])
    monkeypatch.setattr(selftest, "main", lambda report: seen.append(report) or 3)
    with pytest.raises(SystemExit) as exit_:
        runpy.run_path(str(SPEC_ENTRY), run_name="__main__")
    assert exit_.value.code == 3 and seen == [Path("report.txt")]


def test_data_dir_keeps_the_real_configuration_untouched(tmp_path, secrets, platform):
    studio = build_studio(secrets=secrets, platform=platform, plugin_classes=[], data_dir=tmp_path)
    studio.settings.set("a", "b", 1)
    assert (tmp_path / "settings.json").exists()


def test_installer_builds_must_be_able_to_verify_updates(
    qapp, secrets, platform, capsys, monkeypatch
):
    def build(**kwargs):
        return build_studio(secrets=secrets, platform=platform, **kwargs)

    monkeypatch.setattr(selftest.sys, "frozen", True, raising=False)
    monkeypatch.setattr(selftest, "update_verification_problem", lambda: "cannot verify")
    assert selftest.main(build=build) == 1
    assert "cannot verify" in capsys.readouterr().err
