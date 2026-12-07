import plistlib

import pytest

from ultrabarx_studio.domain.ports import Autostart
from ultrabarx_studio.infrastructure.autostart import (
    LaunchAgentAutostart,
    RunKeyAutostart,
    UnsupportedAutostart,
    XdgAutostart,
    detect_autostart,
    launch_command,
)


class FakeRegistry:
    HKEY_CURRENT_USER, REG_SZ = 1, 1

    def __init__(self):
        self.values = {}

    def OpenKey(self, *_):
        return self

    CreateKey = OpenKey

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def QueryValueEx(self, _, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        return self.values[name], 1

    def SetValueEx(self, _, name, __, ___, value):
        self.values[name] = value

    def DeleteValue(self, _, name):
        del self.values[name]


@pytest.fixture(params=["xdg", "launchagent", "runkey"])
def autostart(request, tmp_path):
    command = ["/opt/my app/ubx", "--background"]
    if request.param == "xdg":
        return XdgAutostart(tmp_path / "autostart", command)
    if request.param == "launchagent":
        return LaunchAgentAutostart(tmp_path / "agents", command)
    return RunKeyAutostart(command, FakeRegistry())


def test_contract_enable_disable_is_idempotent(autostart):
    assert isinstance(autostart, Autostart) and autostart.supported
    assert autostart.is_enabled() is False
    autostart.set_enabled(False)
    autostart.set_enabled(True)
    autostart.set_enabled(True)
    assert autostart.is_enabled()
    autostart.set_enabled(False)
    assert autostart.is_enabled() is False


def test_file_contents_quote_paths(tmp_path):
    xdg = XdgAutostart(tmp_path, ["/opt/my app/ubx", "50%", 'a"b'])
    xdg.set_enabled(True)
    text = next(tmp_path.glob("*.desktop")).read_text()
    assert 'Exec="/opt/my app/ubx" 50%% "a\\\\"b"' in text
    agent = LaunchAgentAutostart(tmp_path / "a", ["/x y", "--background"])
    agent.set_enabled(True)
    data = plistlib.loads(next((tmp_path / "a").glob("*.plist")).read_bytes())
    assert data["ProgramArguments"] == ["/x y", "--background"] and data["RunAtLoad"]
    registry = FakeRegistry()
    RunKeyAutostart(["C:\\Program Files\\ubx.exe", "--background"], registry).set_enabled(True)
    assert registry.values["UltraBarXStudio"] == '"C:\\Program Files\\ubx.exe" --background'


@pytest.mark.parametrize(
    ("name", "sandboxed", "cls"),
    [
        ("linux", False, XdgAutostart),
        ("linux", True, UnsupportedAutostart),
        ("darwin", False, LaunchAgentAutostart),
        ("win32", False, RunKeyAutostart),
        ("freebsd", False, UnsupportedAutostart),
    ],
)
def test_detection(tmp_path, name, sandboxed, cls):
    found = detect_autostart(name, env={}, home=tmp_path, sandboxed=sandboxed)
    assert type(found) is cls


def test_unsupported_refuses_to_enable():
    unsupported = UnsupportedAutostart()
    unsupported.set_enabled(False)
    assert not unsupported.is_enabled()
    with pytest.raises(OSError, match="not supported"):
        unsupported.set_enabled(True)


def test_launch_command():
    assert launch_command(True, "/app/ubx") == ["/app/ubx", "--background"]
    assert launch_command(False, "py")[1:3] == ["-m", "ultrabarx_studio.ui.qml_app"]
