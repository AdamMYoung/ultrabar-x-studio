"""The adb wrapper against a stand-in program, and finding adb on each OS."""

import sys
from pathlib import Path

import pytest

from ultrabarx_studio.domain.errors import TransportError
from ultrabarx_studio.infrastructure.platform.adb_locator import candidates, find_adb
from ultrabarx_studio.infrastructure.transport.adb import AdbClient

FAKE = """
import sys, time
args = sys.argv[1:]
mode = args.pop(0)
if args[0] == "connect":
    print("connected to " + args[1] if mode == "ok" else "failed to connect to " + args[1])
elif args[0] == "disconnect":
    sys.exit(1 if mode == "bad" else 0)
elif args[:1] == ["-s"]:
    command = args[3]
    if mode == "bad":
        sys.exit("error: device offline")
    if command == "slow":
        time.sleep(30)
    if command == "long":
        print("x" * 200_000)
    if command == "tail":
        print("one", flush=True)
        print("two", flush=True)
        time.sleep(30)
    print(command)
"""


@pytest.fixture
def adb(tmp_path):
    script = tmp_path / "fake_adb.py"
    script.write_text(FAKE)

    def make(mode="ok"):
        return AdbClient([sys.executable, str(script), mode], "192.168.1.20")

    return make


async def test_connect_shell_and_disconnect(adb):
    client = adb()
    await client.connect()
    # Arguments reach the device's shell quoted, as one string.
    assert (await client.shell("echo", "a; reboot")).strip() == "echo 'a; reboot'"
    await client.disconnect()


async def test_failures_say_what_to_check(adb):
    with pytest.raises(TransportError, match="ADB over Wi-Fi"):
        await adb("refuse").connect()
    with pytest.raises(TransportError, match="ADB over Wi-Fi"):
        await adb("bad").shell("id")
    await adb("bad").disconnect()  # nothing to do about it, so no error


async def test_a_silent_device_times_out(adb):
    with pytest.raises(TransportError, match="in time"):
        await adb().shell("slow", timeout=0.5)


async def test_a_stream_gives_lines_and_stops_the_program(adb):
    seen = []
    async with adb().stream("tail") as lines:
        async for line in lines:
            seen.append(line)
            if len(seen) == 2:
                break
    assert seen == ["one", "two"]


async def test_a_stream_ends_with_the_program_and_skips_oversized_lines(adb):
    async with adb().stream("long") as lines:
        seen = [line async for line in lines]
    assert seen[-1] == "long" and all(len(line) < 100_000 for line in seen)


async def test_missing_program_is_a_transport_error(tmp_path):
    client = AdbClient([str(tmp_path / "no-adb")], "10.0.0.5")
    with pytest.raises(TransportError, match="Could not run adb"):
        await client.shell("id")


@pytest.mark.parametrize(
    ("address", "port"),
    [("8.8.8.8", 5555), ("example.com", 5555), ("-s", 5555), ("10.0.0.5", 0)],
)
def test_only_local_addresses_are_accepted(address, port):
    with pytest.raises(TransportError):
        AdbClient(["adb"], address, port)


def touch(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("")
    return path


@pytest.mark.parametrize(
    ("system", "relative"),
    [
        ("linux", ".local/share/android/platform-tools/adb"),
        ("darwin", "Library/Android/sdk/platform-tools/adb"),
        ("win32", "AppData/Local/Android/Sdk/platform-tools/adb.exe"),
    ],
)
def test_usual_places_per_os(tmp_path, system, relative):
    def find(**kwargs):
        defaults = {
            "platform_name": system,
            "env": {},
            "home": tmp_path,
            "which": lambda _: None,
            "bundled": tmp_path / "none",
        }
        return find_adb(**(defaults | kwargs))

    installed = touch(tmp_path / relative)
    assert find() == installed
    assert find(which=lambda _: "/somewhere/adb") == Path("/somewhere/adb")
    bundled = touch(tmp_path / "app" / "adb")
    assert find(bundled=bundled) == bundled
    sdk = touch(tmp_path / "sdk" / "platform-tools" / installed.name)
    assert find(env={"ANDROID_HOME": str(tmp_path / "sdk")}) == sdk


def test_configured_path_is_used_or_nothing(tmp_path):
    mine = touch(tmp_path / "mine")
    assert find_adb(str(mine), env={}, home=tmp_path) == mine
    assert find_adb(str(tmp_path / "typo"), env={}, home=tmp_path, which=lambda _: "x") is None


def test_nothing_installed(tmp_path):
    assert (
        find_adb(
            platform_name="linux",
            env={},
            home=tmp_path,
            which=lambda _: None,
            bundled=tmp_path / "none",
        )
        is None
    )
    assert candidates("win32", {"LOCALAPPDATA": "L"}, tmp_path)[0].parts[0] == "L"
