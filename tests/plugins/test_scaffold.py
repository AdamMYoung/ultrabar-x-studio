import os
import subprocess
import sys

import pytest
from typer.testing import CliRunner

from ultrabarx_studio.cli.main import app
from ultrabarx_studio.plugins.scaffold import create_plugin_project, package_name


def test_package_name():
    assert package_name("my-plugin") == "my_plugin"


@pytest.mark.parametrize("bad", ["Bad", "x_y", "-a", "a--b", ""])
def test_invalid_names_rejected(tmp_path, bad):
    with pytest.raises(ValueError, match="lowercase"):
        create_plugin_project(bad, tmp_path)


def test_existing_folder_is_not_overwritten(tmp_path):
    create_plugin_project("demo-plugin", tmp_path)
    with pytest.raises(FileExistsError):
        create_plugin_project("demo-plugin", tmp_path)


def test_generated_project_passes_its_own_tests(tmp_path):
    root = create_plugin_project("demo-plugin", tmp_path)
    assert (root / ".github/workflows/ci.yml").exists()
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        cwd=root,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": ""},
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_cli_creates_project_and_reports_errors(tmp_path):
    runner = CliRunner()
    ok = runner.invoke(app, ["plugin", "new", "cli-demo", "--dir", str(tmp_path)])
    assert ok.exit_code == 0 and (tmp_path / "cli-demo" / "pyproject.toml").exists()
    again = runner.invoke(app, ["plugin", "new", "cli-demo", "--dir", str(tmp_path)])
    assert again.exit_code == 1
