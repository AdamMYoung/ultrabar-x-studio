"""Download a release asset; check its SHA-256 and who built it before anyone may use it."""

from __future__ import annotations

import hashlib
import shutil
import tempfile
from pathlib import Path, PurePosixPath

import httpx

from ultrabarx_studio.domain.errors import UpdateError
from ultrabarx_studio.domain.events import UpdateDownloadProgress
from ultrabarx_studio.domain.models import ReleaseAsset, ReleaseInfo
from ultrabarx_studio.domain.ports import EventBus, ProvenanceVerifier
from ultrabarx_studio.infrastructure.updates.github import REPOSITORY

CHECKSUMS = "SHA256SUMS"
MAX_BYTES = 600 * 1024 * 1024
_MAX_CHECKSUM_BYTES = 64 * 1024
_MAX_REDIRECTS = 5
_REDIRECT_HOSTS = (
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
)


def parse_checksums(text: str) -> dict[str, str]:
    """``sha256sum`` output as ``{file name: digest}``; folders in names are ignored.

    A name listed twice with different digests is dropped, so it cannot verify.
    """
    found: dict[str, str] = {}
    clashing: set[str] = set()
    for line in text.splitlines():
        digest, _, path = line.strip().partition(" ")
        name = PurePosixPath(path.strip().lstrip("*")).name
        digest = digest.lower()
        if len(digest) != 64 or not name or any(c not in "0123456789abcdef" for c in digest):
            continue
        if found.setdefault(name, digest) != digest:
            clashing.add(name)
    return {n: d for n, d in found.items() if n not in clashing}


class AssetDownloader:
    """Fetches one asset into a private temporary folder; nothing is ever executed here."""

    def __init__(
        self,
        bus: EventBus,
        provenance: ProvenanceVerifier,
        repository: str = REPOSITORY,
        *,
        max_bytes: int = MAX_BYTES,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        """Only assets of ``repository`` are accepted."""
        self._bus = bus
        self._provenance = provenance
        self._prefix = f"/{repository}/releases/download/"
        self._max_bytes = max_bytes
        self._client = client

    async def download(self, release: ReleaseInfo, asset_name: str) -> Path:
        """Return the verified file; on any failure or cancellation nothing is left behind."""
        asset = self._find(release, asset_name)
        sums = self._find(release, CHECKSUMS)
        client = self._client or httpx.AsyncClient()
        folder = Path(tempfile.mkdtemp(prefix="ubx-update-"))
        try:
            listing = folder / CHECKSUMS
            await self._fetch(client, sums, listing, _MAX_CHECKSUM_BYTES)
            expected = parse_checksums(listing.read_text("utf-8", errors="replace")).get(asset.name)
            if expected is None:
                raise UpdateError(f"The release has no checksum for {asset.name}.")
            target = folder / asset.name
            actual = await self._fetch(client, asset, target, self._max_bytes, progress=True)
            if actual != expected:
                raise UpdateError(f"{asset.name} does not match its checksum.")
            await self._provenance.verify(actual, release.version)
        except BaseException as exc:
            shutil.rmtree(folder, ignore_errors=True)
            if isinstance(exc, httpx.HTTPError | OSError):
                raise UpdateError(f"Download failed: {exc}") from exc
            raise
        finally:
            if self._client is None:
                await client.aclose()
        return target

    def _find(self, release: ReleaseInfo, name: str) -> ReleaseAsset:
        if not name or name in (".", "..") or "/" in name or "\\" in name:
            raise UpdateError(f"Unsafe file name: {name!r}")
        for asset in release.assets:
            if asset.name == name:
                url = httpx.URL(asset.url)
                if url.scheme != "https" or url.host != "github.com":
                    raise UpdateError(f"Refusing to download from {asset.url}")
                if not url.path.startswith(self._prefix):
                    raise UpdateError(f"{asset.url} is not a release file of this project.")
                return asset
        raise UpdateError(f"The release has no file called {name}.")

    async def _fetch(
        self,
        client: httpx.AsyncClient,
        asset: ReleaseAsset,
        target: Path,
        limit: int,
        *,
        progress: bool = False,
    ) -> str:
        """Stream ``asset`` to ``target`` and return its SHA-256."""
        url = httpx.URL(asset.url)
        for _ in range(_MAX_REDIRECTS + 1):
            async with client.stream("GET", url, follow_redirects=False) as response:
                if response.is_redirect:
                    url = url.join(response.headers.get("Location", ""))
                    if url.scheme != "https" or url.host not in _REDIRECT_HOSTS:
                        raise UpdateError(f"Refusing redirect to {url}")
                    continue
                if response.status_code != 200:
                    raise UpdateError(f"Download of {asset.name} answered {response.status_code}.")
                digest, received = hashlib.sha256(), 0
                with target.open("wb") as handle:
                    async for chunk in response.aiter_bytes():
                        received += len(chunk)
                        if received > limit:
                            raise UpdateError(f"{asset.name} is larger than allowed.")
                        digest.update(chunk)
                        handle.write(chunk)
                        if progress:
                            event = UpdateDownloadProgress(asset.name, received, asset.size)
                            await self._bus.publish(event)
                return digest.hexdigest()
        raise UpdateError(f"Too many redirects for {asset.name}.")
