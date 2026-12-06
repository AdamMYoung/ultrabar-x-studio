import pytest

from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.infrastructure.platform import (
    LinuxPlatform,
    MacPlatform,
    SubprocessPlatform,
    WindowsPlatform,
    detect_platform,
)


@pytest.mark.parametrize(
    ("name", "cls"),
    [
        ("linux", LinuxPlatform),
        ("darwin", MacPlatform),
        ("win32", WindowsPlatform),
        ("freebsd", SubprocessPlatform),
    ],
)
def test_detect_platform(name, cls):
    assert type(detect_platform(name)) is cls
    assert detect_platform() is not None


async def test_base_platform_volume_unsupported():
    with pytest.raises(ActionError):
        await SubprocessPlatform().set_volume(10)
    with pytest.raises(ActionError):
        await SubprocessPlatform().toggle_mute()


async def test_launch_program_errors_are_wrapped():
    with pytest.raises(ActionError, match="Could not start"):
        await SubprocessPlatform().launch_program("/nonexistent/binary", [])


async def test_launch_program_starts_process():
    await SubprocessPlatform().launch_program("true", [])


async def test_open_url_delegates_to_webbrowser(monkeypatch):
    opened = []
    monkeypatch.setattr("webbrowser.open", lambda url: opened.append(url) or True)
    await SubprocessPlatform().open_url("https://example.com")
    assert opened == ["https://example.com"]


class Recording(LinuxPlatform):
    def __init__(self):
        self.argv = []

    async def _run(self, *argv):
        self.argv.append(argv)


async def test_linux_and_mac_volume_commands():
    linux = Recording()
    await linux.set_volume(30)
    await linux.toggle_mute()
    assert linux.argv[0] == ("pactl", "set-sink-volume", "@DEFAULT_SINK@", "30%")
    assert linux.argv[1][1] == "set-sink-mute"

    mac = MacPlatform()
    mac._run = lambda *a: _rec(mac, a)  # type: ignore[method-assign]
    mac.argv = []
    await mac.set_volume(5)
    await mac.toggle_mute()
    assert "output volume 5" in mac.argv[0][2] and "muted" in mac.argv[1][2]


async def _rec(obj, argv):
    obj.argv.append(argv)


async def test_run_reports_missing_binary_and_failure():
    base = SubprocessPlatform()
    with pytest.raises(ActionError, match="unavailable"):
        await base._run("/nonexistent/binary")
    with pytest.raises(ActionError, match="failed"):
        await base._run("false")
    await base._run("true")
