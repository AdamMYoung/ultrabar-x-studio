import asyncio
import hashlib
import tempfile

import httpx
import pytest
import respx

from ultrabarx_studio.domain.errors import UpdateError
from ultrabarx_studio.domain.events import UpdateDownloadProgress
from ultrabarx_studio.domain.models import ReleaseAsset, ReleaseInfo
from ultrabarx_studio.infrastructure.updates import AssetDownloader, parse_checksums

BASE = "https://github.com/AdamMYoung/ultrabar-x-studio/releases/download/v1/"
NAME = "UltraBarXStudio-linux"
DATA = b"binary" * 100
GOOD = f"{hashlib.sha256(DATA).hexdigest()}  ./linux/{NAME}\n"


def release(url=BASE + NAME, extra=()):
    return ReleaseInfo(
        "v1",
        assets=(
            ReleaseAsset(NAME, url, len(DATA)),
            ReleaseAsset("SHA256SUMS", BASE + "SHA256SUMS"),
            *extra,
        ),
    )


class Trusting:
    """A provenance check that passes and remembers what it was asked."""

    def __init__(self):
        self.asked = []

    async def verify(self, digest, tag):
        self.asked.append((digest, tag))


class Refusing:
    async def verify(self, digest, tag):
        raise UpdateError("not signed")


@pytest.fixture(autouse=True)
def temp_root(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    return tmp_path


def serve(sums=GOOD, data=DATA):
    respx.get(BASE + "SHA256SUMS").respond(200, text=sums)
    respx.get(BASE + NAME).respond(200, content=data)


@respx.mock
async def test_verified_download_follows_allowed_redirect_and_reports_progress(bus):
    seen = []
    bus.subscribe(UpdateDownloadProgress, seen.append)
    cdn = "https://objects.githubusercontent.com/file"
    respx.get(BASE + "SHA256SUMS").respond(200, text=GOOD)
    respx.get(BASE + NAME).respond(302, headers={"Location": cdn})
    respx.get(cdn).respond(200, content=DATA)
    path = await AssetDownloader(bus, Trusting()).download(release(), NAME)
    assert path.read_bytes() == DATA
    assert seen[-1].received == len(DATA) and seen[-1].total == len(DATA)


@pytest.mark.parametrize(
    ("sums", "data", "limit", "message"),
    [
        (GOOD, DATA + b"!", 10_000, "does not match"),
        ("nothing here\n", DATA, 10_000, "no checksum"),
        (GOOD, DATA, 10, "larger than allowed"),
        (GOOD + f"{'0' * 64}  other/{NAME}\n", DATA, 10_000, "no checksum"),
    ],
)
@respx.mock
async def test_bad_downloads_leave_nothing_behind(bus, temp_root, sums, data, limit, message):
    serve(sums, data)
    with pytest.raises(UpdateError, match=message):
        await AssetDownloader(bus, Trusting(), max_bytes=limit).download(release(), NAME)
    assert list(temp_root.glob("ubx-update-*")) == []


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(404), "404"),
        (httpx.Response(302, headers={"Location": "https://evil.example/x"}), "Refusing redirect"),
        (httpx.Response(302, headers={"Location": "http://github.com/x"}), "Refusing redirect"),
        (httpx.Response(302, headers={"Location": BASE + NAME}), "Too many redirects"),
    ],
)
@respx.mock
async def test_bad_responses(bus, response, message):
    respx.get(BASE + "SHA256SUMS").respond(200, text=GOOD)
    respx.get(BASE + NAME).mock(return_value=response)
    with pytest.raises(UpdateError, match=message):
        await AssetDownloader(bus, Trusting()).download(release(), NAME)


@respx.mock
async def test_network_error_with_injected_client(bus, temp_root):
    respx.get(BASE + "SHA256SUMS").mock(side_effect=httpx.ConnectError("down"))
    async with httpx.AsyncClient() as client:
        with pytest.raises(UpdateError, match="Download failed"):
            await AssetDownloader(bus, Trusting(), client=client).download(release(), NAME)
    assert list(temp_root.glob("ubx-update-*")) == []


@respx.mock
async def test_cancel_cleans_up(bus, temp_root):
    serve()
    started = asyncio.Event()

    async def stall(_):
        started.set()
        await asyncio.sleep(10)

    bus.subscribe(UpdateDownloadProgress, stall)
    task = asyncio.create_task(AssetDownloader(bus, Trusting()).download(release(), NAME))
    await asyncio.wait_for(started.wait(), 2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert list(temp_root.glob("ubx-update-*")) == []


@pytest.mark.parametrize(
    ("url", "name", "message"),
    [
        ("http://github.com/x", NAME, "Refusing"),
        ("https://evil.example/x", NAME, "Refusing"),
        ("https://github.com/someone/else/releases/download/v1/a", NAME, "not a release file"),
        (BASE + NAME, "missing", "no file called"),
        (BASE + NAME, "../x", "Unsafe"),
        (BASE + NAME, "..", "Unsafe"),
    ],
)
async def test_refuses_untrusted_inputs(bus, url, name, message):
    with pytest.raises(UpdateError, match=message):
        await AssetDownloader(bus, Trusting()).download(release(url), name)


def test_parse_checksums_handles_binary_marker_and_noise():
    digest = "a" * 64
    text = f"{digest} *dir/file\nzz  bad\n{'g' * 64}  nothex\n\n{digest}  file\n"
    assert parse_checksums(text) == {"file": digest}


@respx.mock
async def test_provenance_is_checked_and_a_refusal_leaves_nothing(bus, temp_root):
    serve()
    checker = Trusting()
    await AssetDownloader(bus, checker).download(release(), NAME)
    assert checker.asked == [(hashlib.sha256(DATA).hexdigest(), "v1")]
    before = set(temp_root.iterdir())
    with pytest.raises(UpdateError, match="not signed"):
        await AssetDownloader(bus, Refusing()).download(release(), NAME)
    assert set(temp_root.iterdir()) == before
