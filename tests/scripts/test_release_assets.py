import subprocess
import sys
from pathlib import Path

import pytest

from ultrabarx_studio.infrastructure.updates import installer_asset_name

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "check_release_assets.py"
SAMPLE = [
    "dist/ultrabarx_studio-0.2.0-py3-none-any.whl",
    "windows/UltraBarXStudio-windows-x64.exe",
    "macos/UltraBarXStudio-macos-arm64",
    "flatpak/ultrabarx-studio.flatpak",
]


def make(folder, files, listed=None):
    for name in files:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(b"x")
    lines = [f"{'0' * 64}  ./{n}" for n in (files if listed is None else listed)]
    (folder / "SHA256SUMS").write_text("\n".join(lines) + "\n")


def run(*args):
    command = [sys.executable, str(SCRIPT), *args]  # our own script, fixed arguments
    return subprocess.run(command, capture_output=True, text=True)  # noqa: S603


def test_sample_release_passes(tmp_path):
    make(tmp_path, SAMPLE)
    assert run(str(tmp_path)).returncode == 0


@pytest.mark.parametrize(
    ("files", "listed", "message"),
    [
        (SAMPLE[:2], None, "missing UltraBarXStudio-macos-arm64"),
        ([*SAMPLE, "x/UltraBarXStudio.exe"], None, "unexpected installer name"),
        ([*SAMPLE, "other/ultrabarx-studio.flatpak"], None, "two files are called"),
        (SAMPLE, SAMPLE[1:], "does not list"),
    ],
)
def test_drift_fails(tmp_path, files, listed, message):
    make(tmp_path, files, listed)
    result = run(str(tmp_path))
    assert result.returncode == 1 and message in result.stdout


def test_usage():
    assert run().returncode == 2


@pytest.mark.parametrize(
    ("system", "machine", "name"),
    [
        ("win32", "AMD64", "UltraBarXStudio-windows-x64.exe"),
        ("darwin", "arm64", "UltraBarXStudio-macos-arm64"),
        ("darwin", "x86_64", None),
        ("linux", "x86_64", None),
        ("win32", "riscv", None),
    ],
)
def test_updater_names_match_the_release_contract(system, machine, name):
    assert installer_asset_name(system, machine) == name
    if name:
        assert name in SCRIPT.read_text()
        assert installer_asset_name() is None or installer_asset_name().startswith("UltraBar")
