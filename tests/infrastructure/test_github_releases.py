import httpx
import pytest
import respx

from ultrabarx_studio.domain.errors import UpdateError
from ultrabarx_studio.domain.ports import UpdateSource
from ultrabarx_studio.infrastructure.updates import GitHubReleaseSource

URL = "https://api.github.com/repos/AdamMYoung/ultrabar-x-studio/releases"
BODY = [
    {
        "tag_name": "v1.2.0",
        "body": None,
        "html_url": "https://github.com/x",
        "assets": [{"name": "SHA256SUMS", "browser_download_url": "https://d/s", "size": 12}],
    },
    {"tag_name": "v1.3.0rc1", "prerelease": True, "body": "rc"},
    {"tag_name": "v9.9.9", "draft": True},
]


@respx.mock
async def test_parses_releases_ignores_drafts_and_sends_nothing_identifying():
    route = respx.get(URL).respond(200, json=BODY, headers={"ETag": '"abc"'})
    source = GitHubReleaseSource("0.1.0")
    assert isinstance(source, UpdateSource)
    releases = await source.releases()
    assert [r.version for r in releases] == ["v1.2.0", "v1.3.0rc1"]
    assert releases[0].assets[0].name == "SHA256SUMS" and releases[0].notes == ""
    assert releases[1].prerelease
    sent = route.calls.last.request.headers
    assert sent["user-agent"] == "ultrabarx-studio/0.1.0"
    assert "authorization" not in sent and "if-none-match" not in sent


@respx.mock
async def test_etag_gives_cached_result_on_304():
    route = respx.get(URL)
    route.side_effect = [
        httpx.Response(200, json=BODY, headers={"ETag": '"abc"'}),
        httpx.Response(304),
    ]
    source = GitHubReleaseSource("0.1.0")
    first = await source.releases()
    assert await source.releases() == first
    assert route.calls.last.request.headers["if-none-match"] == '"abc"'


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(403), "rate limit"),
        (httpx.Response(429), "rate limit"),
        (httpx.Response(404), "404"),
        (httpx.Response(302, headers={"Location": "https://evil.example"}), "302"),
        (httpx.Response(200, text="<html>"), "unexpected"),
        (httpx.Response(200, json={"message": "x"}), "unexpected"),
        (httpx.Response(200, json=[{"nope": 1}]), "unexpected"),
    ],
)
@respx.mock
async def test_failures_raise_update_error(response, message):
    respx.get(URL).mock(return_value=response)
    with pytest.raises(UpdateError, match=message):
        await GitHubReleaseSource("0.1.0").releases()


@respx.mock
async def test_network_error_and_injected_client():
    respx.get(URL).mock(side_effect=httpx.ConnectTimeout("slow"))
    async with httpx.AsyncClient() as client:
        with pytest.raises(UpdateError, match="reach GitHub"):
            await GitHubReleaseSource("0.1.0", client=client).releases()
