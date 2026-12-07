import json

import pytest

from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.infrastructure.platform import (
    LinuxPlatform,
    MacPlatform,
    SubprocessPlatform,
    WindowsPlatform,
)


def recording(cls, output=""):
    platform = cls()
    platform.argv = []

    async def run(*argv):
        platform.argv.append(argv)
        return output

    platform._run = run
    return platform


async def test_linux_names_the_chosen_device_and_microphone():
    linux = recording(LinuxPlatform, "Volume: mono: 100 / 40% / -1 dB")
    await linux.set_volume(10, "hdmi")
    await linux.change_volume(5, mic=True)
    await linux.toggle_mute("mic1", mic=True)
    assert linux.argv == [
        ("pactl", "set-sink-volume", "hdmi", "10%"),
        ("pactl", "get-source-volume", "@DEFAULT_SOURCE@"),
        ("pactl", "set-source-volume", "@DEFAULT_SOURCE@", "45%"),
        ("pactl", "set-source-mute", "mic1", "toggle"),
    ]
    with pytest.raises(ActionError, match="device name"):
        await linux.toggle_mute("--help")


async def test_linux_lists_devices_without_monitors():
    listed = [
        {"name": "alsa_output.a", "description": "Speakers"},
        {"name": "alsa_output.a.monitor", "description": "Monitor of Speakers"},
        {"name": "bare"},
    ]
    linux = recording(LinuxPlatform, json.dumps(listed))
    assert await linux.audio_devices(mic=True) == [("alsa_output.a", "Speakers"), ("bare", "bare")]
    assert linux.argv[0][-1] == "sources"
    for broken in ("not json", "[{}]", "5"):
        assert await recording(LinuxPlatform, broken).audio_devices() == []


async def test_mac_microphone_level_but_no_device_choice_or_mute():
    mac = recording(MacPlatform)
    await mac.set_volume(5, mic=True)
    await mac.change_volume(5, mic=True)
    assert all("input volume" in call[2] for call in mac.argv)
    with pytest.raises(ActionError, match="device"):
        await mac.set_volume(5, "hdmi")
    with pytest.raises(ActionError, match="not supported"):
        await mac.toggle_mute(mic=True)


@pytest.mark.parametrize("cls", [WindowsPlatform, MacPlatform, SubprocessPlatform])
async def test_other_systems_offer_no_devices(cls):
    assert await cls().audio_devices() == []


async def test_windows_refuses_rather_than_changing_the_wrong_device():
    for call in (
        WindowsPlatform().set_volume(5, "hdmi"),
        WindowsPlatform().change_volume(5, mic=True),
        WindowsPlatform().toggle_mute(mic=True),
    ):
        with pytest.raises(ActionError, match="not supported"):
            await call
