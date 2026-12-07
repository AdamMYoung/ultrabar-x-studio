"""Releases from the GitHub REST API: anonymous, cached with ETags, pinned to api.github.com."""

from __future__ import annotations

from typing import Any

import httpx

from ultrabarx_studio.domain.errors import UpdateError
from ultrabarx_studio.domain.models import ReleaseAsset, ReleaseInfo

REPOSITORY = "AdamMYoung/ultrabar-x-studio"
_API = "https://api.github.com"


class GitHubReleaseSource:
    """Implements ``UpdateSource``. Sends no token and nothing identifying the user."""

    def __init__(
        self,
        version: str,
        repository: str = REPOSITORY,
        *,
        client: httpx.AsyncClient | None = None,
        timeout: float = 10.0,
    ) -> None:
        """``version`` only appears in the User-Agent; ``client`` is for tests."""
        self._url = f"{_API}/repos/{repository}/releases"
        self._headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": f"ultrabarx-studio/{version}",
        }
        self._client = client
        self._timeout = timeout
        self._etag: str | None = None
        self._cached: list[ReleaseInfo] = []

    async def releases(self) -> list[ReleaseInfo]:
        """Published (non-draft) releases; raises :class:`UpdateError` when that fails."""
        headers = dict(self._headers)
        if self._etag:
            headers["If-None-Match"] = self._etag
        try:
            response = await self._get(headers)
        except httpx.HTTPError as exc:
            raise UpdateError(f"Could not reach GitHub: {exc}") from exc
        if response.status_code == 304:
            return list(self._cached)
        if response.status_code in (403, 429):
            raise UpdateError("GitHub's rate limit was reached; try again later.")
        if response.status_code != 200:
            raise UpdateError(f"GitHub answered {response.status_code}.")
        try:
            found = [_release(item) for item in response.json() if not item.get("draft")]
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise UpdateError("GitHub sent an unexpected response.") from exc
        self._cached, self._etag = found, response.headers.get("ETag")
        return list(found)

    async def _get(self, headers: dict[str, str]) -> httpx.Response:
        if self._client is not None:
            return await self._client.get(self._url, headers=headers, timeout=self._timeout)
        # Redirects stay off so the request can never leave api.github.com.
        async with httpx.AsyncClient(follow_redirects=False) as client:
            return await client.get(self._url, headers=headers, timeout=self._timeout)


def _release(item: dict[str, Any]) -> ReleaseInfo:
    assets = tuple(
        ReleaseAsset(str(a["name"]), str(a["browser_download_url"]), int(a.get("size", 0)))
        for a in item.get("assets", [])
    )
    return ReleaseInfo(
        version=str(item["tag_name"]),
        notes=str(item.get("body") or ""),
        assets=assets,
        prerelease=bool(item.get("prerelease")),
        url=str(item.get("html_url", "")),
    )
