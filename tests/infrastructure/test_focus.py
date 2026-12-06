import pytest

from ultrabarx_studio.domain.ports import FocusSource
from ultrabarx_studio.infrastructure.focus import (
    UnsupportedFocus,
    WindowsFocus,
    X11Focus,
    detect_focus_source,
)


@pytest.mark.parametrize(
    ("name", "env", "cls"),
    [
        ("linux", {"DISPLAY": ":0"}, X11Focus),
        ("linux", {"DISPLAY": ":0", "WAYLAND_DISPLAY": "wayland-0"}, UnsupportedFocus),
        ("linux", {}, UnsupportedFocus),
        ("win32", {}, WindowsFocus),
        ("darwin", {}, UnsupportedFocus),
    ],
)
def test_detect_focus_source(name, env, cls):
    source = detect_focus_source(name, env)
    assert type(source) is cls and isinstance(source, FocusSource)
    assert detect_focus_source() is not None


async def test_unsupported_never_knows():
    assert await UnsupportedFocus().current() is None


class FakeX11(X11Focus):
    def __init__(self, root, cls):
        self.root, self.cls = root, cls

    async def _xprop(self, *args):
        return self.root if args[0] == "-root" else self.cls


async def test_x11_parses_active_window_class():
    ok = FakeX11(
        "_NET_ACTIVE_WINDOW(WINDOW): window id # 0x3c00007",
        'WM_CLASS(STRING) = "navigator", "Firefox"',
    )
    assert await ok.current() == "firefox"
    assert await FakeX11("window id # 0x0", "").current() is None
    assert await FakeX11("garbage", "").current() is None
    assert await FakeX11("window id # 0x1", "no class").current() is None


async def test_x11_missing_or_failing_xprop(monkeypatch):
    monkeypatch.setenv("PATH", "/nonexistent")
    assert await X11Focus().current() is None
