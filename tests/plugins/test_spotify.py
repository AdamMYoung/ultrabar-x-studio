import pytest

from ultrabarx_studio.app import build_studio
from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.domain.models import ActionRequest, NowPlaying
from ultrabarx_studio.plugins.api.testing import check_plugin_conformance
from ultrabarx_studio.plugins.builtin.spotify import SpotifyPlugin
from ultrabarx_studio.plugins.builtin.spotify.plugin import describe_track


@pytest.fixture
async def studio(settings, secrets, platform):
    s = build_studio(
        settings=settings, secrets=secrets, platform=platform, plugin_classes=[SpotifyPlugin]
    )
    await s.plugins.start(s.plugin_classes)
    yield s
    await s.stop()


def test_conforms_to_the_sdk():
    assert check_plugin_conformance(SpotifyPlugin) == []


async def test_actions_reach_the_player(studio, platform):
    for action in ("play_pause", "next", "previous", "volume_up", "volume_down"):
        await studio.controls.run(ActionRequest(f"spotify.{action}", {}))
    assert platform.calls == [
        ("spotify", "play_pause"),
        ("spotify", "next"),
        ("spotify", "previous"),
        ("spotify", "volume", 5),
        ("spotify", "volume", -5),
    ]
    for step in ("x", "0", "101"):
        with pytest.raises(ActionError, match="step"):
            await studio.controls.run(ActionRequest("spotify.volume_up", {"step": step}))


async def test_now_playing_is_a_named_reading_in_words(studio, platform):
    platform.playing = NowPlaying(True, "Song", "Band")
    (sample,) = await studio.metrics.sample_once()
    assert (sample.key, sample.name, sample.value) == (
        "spotify.now_playing",
        "Spotify: now playing",
        1.0,
    )
    assert sample.display() == "Song — Band"


async def test_unsupported_systems_have_no_reading(studio, platform, monkeypatch):
    async def refuse(player):
        raise ActionError("no")

    monkeypatch.setattr(platform, "now_playing", refuse)
    assert list(await studio.metrics.sample_once()) == []


@pytest.mark.parametrize(
    ("now", "words"),
    [
        (None, "Not running"),
        (NowPlaying(False), "Nothing playing"),
        (NowPlaying(False, "Song"), "Paused: Song"),
        (NowPlaying(True, "Song"), "Song"),
    ],
)
def test_words(now, words):
    assert describe_track(now) == words
