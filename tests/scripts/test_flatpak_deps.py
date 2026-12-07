import json
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import flatpak_deps  # noqa: E402


def wheel(name, tags, digest="a"):
    return {"url": f"https://example.invalid/{name}-1.0-{tags}.whl", "hash": f"sha256:{digest}"}


LOCK = {
    "package": [
        {
            "name": "ultrabarx-studio",
            "dependencies": [
                {"name": "pure"},
                {"name": "win", "marker": "sys_platform == 'win32'"},
            ],
            "optional-dependencies": {"gui": [{"name": "pyside6"}, {"name": "native"}]},
        },
        {
            "name": "pure",
            "version": "1.0",
            "dependencies": [{"name": "withextra", "extra": ["speed"]}],
            "wheels": [wheel("pure", "py3-none-any")],
        },
        {
            "name": "native",
            "version": "1.0",
            "wheels": [
                wheel("native", "cp313-cp313-manylinux_2_28_x86_64", "x"),
                wheel("native", "cp313-cp313-manylinux_2_28_aarch64", "y"),
                wheel("native", "cp313-cp313-macosx_11_0_arm64", "z"),
            ],
        },
        {
            "name": "withextra",
            "version": "1.0",
            "wheels": [wheel("withextra", "py3-none-any")],
            "optional-dependencies": {"speed": [{"name": "fast"}]},
        },
        {"name": "fast", "version": "1.0", "wheels": [wheel("fast", "py3-none-any")]},
        {"name": "win", "version": "1.0", "wheels": []},
        {"name": "pyside6", "version": "6", "wheels": []},
    ]
}


def test_module_lists_linux_wheels_for_the_runtime_closure():
    sources = flatpak_deps.module(LOCK)["sources"]
    by_file = {s["url"].rsplit("/", 1)[1].split("-")[0]: s for s in sources}
    assert sorted(by_file) == ["fast", "native", "pure", "withextra"]
    assert len(sources) == 5 and "only-arches" not in by_file["pure"]
    native = [s for s in sources if "native" in s["url"]]
    assert sorted((s["sha256"], *s["only-arches"]) for s in native) == [
        ("x", "x86_64"),
        ("y", "aarch64"),
    ]


def test_a_dependency_without_a_usable_wheel_fails_loudly():
    with pytest.raises(ValueError, match="No x86_64 wheel for win"):
        flatpak_deps.pick_wheel({"name": "win", "version": "1", "wheels": []}, "x86_64")


def test_committed_dependency_list_matches_the_lock_file():
    assert flatpak_deps.OUTPUT.read_text() == flatpak_deps.render()
    names = json.dumps(json.loads(flatpak_deps.OUTPUT.read_text())).lower()
    assert "qasync" in names and "pyside6-" not in names
    assert tomllib.loads((ROOT / "uv.lock").read_text())["package"]


def test_check_mode_reports_a_stale_list(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(flatpak_deps, "OUTPUT", tmp_path / "deps.json")
    assert flatpak_deps.main(["--check"]) == 1
    assert "out of date" in capsys.readouterr().err
    assert flatpak_deps.main([]) == 0 and flatpak_deps.main(["--check"]) == 0
