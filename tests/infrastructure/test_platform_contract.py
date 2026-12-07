"""Every OS adapter must satisfy the same PlatformServices behaviour."""

import sys

import pytest

from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.ports import PlatformServices
from ultrabarx_studio.infrastructure.platform import (
    LinuxPlatform,
    MacPlatform,
    SubprocessPlatform,
    WindowsPlatform,
)


class FakeEndpoint:
    def __init__(self):
        self.level = None
        self.muted = 0

    def SetMasterVolumeLevelScalar(self, level, ctx):
        self.level = level

    def GetMasterVolumeLevelScalar(self):
        return self.level

    def GetMute(self):
        return self.muted

    def SetMute(self, value, ctx):
        self.muted = value


class FakeWindows(WindowsPlatform):
    def __init__(self):
        self.endpoint = FakeEndpoint()

    def _endpoint(self):
        return self.endpoint


@pytest.fixture(params=[LinuxPlatform, MacPlatform, FakeWindows, SubprocessPlatform])
def adapter(request, monkeypatch):
    instance = request.param()
    calls = []

    async def fake_run(*argv):
        calls.append(argv)

    monkeypatch.setattr(instance, "_run", fake_run, raising=False)
    instance.calls = calls
    return instance


def test_adapter_satisfies_port(adapter):
    assert isinstance(adapter, PlatformServices)


async def test_open_url_and_launch_never_use_a_shell(adapter, monkeypatch):
    opened = []
    monkeypatch.setattr("webbrowser.open", lambda url: opened.append(url) or True)
    await adapter.open_url("https://example.com")
    assert opened == ["https://example.com"]
    with pytest.raises(ActionError):
        await adapter.launch_program("/nonexistent/program", ["; rm -rf /"])


async def test_volume_and_mute_work_or_report_unsupported(adapter):
    if type(adapter) is SubprocessPlatform:
        with pytest.raises(ActionError):
            await adapter.set_volume(10)
        with pytest.raises(ActionError):
            await adapter.toggle_mute()
        return
    await adapter.set_volume(40)
    await adapter.toggle_mute()
    if isinstance(adapter, FakeWindows):
        assert adapter.endpoint.level == 0.4 and adapter.endpoint.muted == 1
        await adapter.toggle_mute()
        assert adapter.endpoint.muted == 0
    else:
        assert len(adapter.calls) == 2


async def test_windows_without_pycaw_gives_a_helpful_error(monkeypatch):
    # CI installs pycaw on Windows, so make its absence explicit.
    for module in ("comtypes", "pycaw", "pycaw.pycaw"):
        monkeypatch.setitem(sys.modules, module, None)
    with pytest.raises(ActionError, match="windows"):
        await WindowsPlatform().set_volume(10)


@pytest.mark.parametrize(
    ("start", "step", "end"), [(0.4, 5, 0.45), (0.98, 5, 1.0), (0.02, -5, 0.0)]
)
async def test_windows_volume_steps_stay_in_range(start, step, end):
    windows = FakeWindows()
    windows.endpoint.level = start
    await windows.change_volume(step)
    assert windows.endpoint.level == pytest.approx(end)


async def test_base_platform_cannot_step_volume():
    with pytest.raises(ActionError):
        await SubprocessPlatform().change_volume(5)
