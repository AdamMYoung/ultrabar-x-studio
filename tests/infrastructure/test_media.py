import pytest

from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.models import NowPlaying
from ultrabarx_studio.infrastructure.platform import (
    LinuxPlatform,
    MacPlatform,
    SubprocessPlatform,
)
from ultrabarx_studio.infrastructure.platform.linux import variant_text

TRACK = (
    "(<{'mpris:length': <uint64 1>, 'xesam:artist': <['The Band', 'Other']>, "
    "'xesam:title': <\"Don't stop\">}>,)"
)
GONE = "gdbus failed: Error: GDBus.Error:org.freedesktop.DBus.Error.ServiceUnknown: no"


def scripted(cls, *replies):
    platform = cls()
    platform.argv = []
    queue = list(replies)

    async def run(*argv):
        platform.argv.append(argv)
        reply = queue.pop(0) if queue else ""
        if isinstance(reply, Exception):
            raise reply
        return reply

    platform._run = run
    return platform


def test_reading_gdbus_text():
    assert variant_text(TRACK, "xesam:title") == "Don't stop"
    assert variant_text(TRACK, "xesam:artist") == "The Band"
    assert variant_text("'a': <'x \\' y'>", "a") == "x ' y"
    assert variant_text(TRACK, "xesam:album") == ""
    assert variant_text("'a': <'\\N{nope}'>", "a") == ""


async def test_linux_now_playing_and_commands():
    linux = scripted(LinuxPlatform, "(<'Playing'>,)", TRACK)
    assert await linux.now_playing("spotify") == NowPlaying(True, "Don't stop", "The Band")
    await linux.media_command("spotify", "play_pause")
    assert linux.argv[-1][-1] == "--method=org.mpris.MediaPlayer2.Player.PlayPause"
    assert "--dest=org.mpris.MediaPlayer2.spotify" in linux.argv[-1]


@pytest.mark.parametrize(("now", "step", "then"), [("0.5", 5, "<0.550>"), ("0.98", 5, "<1.000>")])
async def test_linux_player_volume(now, step, then):
    linux = scripted(LinuxPlatform, f"(<{now}>,)")
    await linux.media_change_volume("spotify", step)
    assert linux.argv[-1][-1] == then


async def test_linux_says_when_the_player_is_not_running():
    assert await scripted(LinuxPlatform, ActionError(GONE)).now_playing("spotify") is None
    for call in ("media_command", "media_change_volume"):
        linux = scripted(LinuxPlatform, ActionError(GONE))
        with pytest.raises(ActionError, match="Spotify is not running"):
            await getattr(linux, call)("spotify", "next" if call == "media_command" else 5)
    with pytest.raises(ActionError, match="unavailable"):
        await scripted(LinuxPlatform, ActionError("gdbus is unavailable")).now_playing("spotify")
    with pytest.raises(ActionError, match="volume"):
        await scripted(LinuxPlatform, "()").media_change_volume("spotify", 5)


async def test_mac_asks_without_starting_the_app():
    mac = scripted(MacPlatform, "true\n", "playing\nSong\nBand\n")
    assert await mac.now_playing("spotify") == NowPlaying(True, "Song", "Band")
    assert "is running" in mac.argv[0][2]
    mac = scripted(MacPlatform, "true\n", "", "true\n")
    await mac.media_command("spotify", "next")
    await mac.media_change_volume("spotify", -5)
    assert mac.argv[1][2] == 'tell application "Spotify" to next track'
    assert "sound volume + -5" in mac.argv[3][2]
    assert await scripted(MacPlatform, "false\n").now_playing("spotify") is None
    for call, arg in (("media_command", "next"), ("media_change_volume", 5)):
        with pytest.raises(ActionError, match="not running"):
            await getattr(scripted(MacPlatform, "false\n"), call)("spotify", arg)


async def test_other_systems_say_so():
    base = SubprocessPlatform()
    for call in (
        base.now_playing("spotify"),
        base.media_command("spotify", "next"),
        base.media_change_volume("spotify", 5),
    ):
        with pytest.raises(ActionError, match="not supported"):
            await call
