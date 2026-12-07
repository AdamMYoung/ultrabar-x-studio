"""Checks for new Studio releases and announces them. Never raises into startup."""

from __future__ import annotations

import asyncio
import contextlib

import structlog
from packaging.version import InvalidVersion, Version

from ultrabarx_studio.domain.events import UpdateAvailable
from ultrabarx_studio.domain.models import InstallChannel, ReleaseInfo
from ultrabarx_studio.domain.ports import EventBus, SettingsStore, UpdateSource

_log = structlog.get_logger(__name__)

NAMESPACE = "updates"
DEFAULT_INTERVAL_HOURS = 24.0


def _parse(text: str) -> Version | None:
    try:
        return Version(text.lstrip("v"))
    except InvalidVersion:
        return None


class UpdateService:
    """Looks for a newer release on start and then periodically."""

    def __init__(
        self,
        source: UpdateSource,
        settings: SettingsStore,
        bus: EventBus,
        current: str,
        channel: InstallChannel = InstallChannel.PYPI,
    ) -> None:
        """``current`` is the running version string; ``channel`` is how Studio was installed."""
        self.channel = channel
        self._source = source
        self._settings = settings
        self._bus = bus
        self._current = current
        self._latest: ReleaseInfo | None = None
        self.last_error: str | None = None
        """Why the most recent check failed, or ``None``."""
        self._task: asyncio.Task[None] | None = None

    @property
    def latest(self) -> ReleaseInfo | None:
        """The newest release found that is newer than the running version, if any."""
        return self._latest

    @property
    def enabled(self) -> bool:
        """False when the user turned checking off, and always for development checkouts."""
        return self.channel is not InstallChannel.DEV and bool(
            self._settings.get(NAMESPACE, "check", True)
        )

    @property
    def prerelease(self) -> bool:
        """True when the user opted into pre-releases."""
        return bool(self._settings.get(NAMESPACE, "prerelease", False))

    @property
    def interval_seconds(self) -> float:
        """Hours between checks, from settings."""
        raw = self._settings.get(NAMESPACE, "interval_hours", DEFAULT_INTERVAL_HOURS)
        hours = float(raw) if isinstance(raw, int | float) and raw > 0 else DEFAULT_INTERVAL_HOURS
        return hours * 3600

    def set_enabled(self, enabled: bool) -> None:
        """Turn automatic checks on or off."""
        self._settings.set(NAMESPACE, "check", enabled)

    def set_prerelease(self, enabled: bool) -> None:
        """Opt in or out of pre-releases."""
        self._settings.set(NAMESPACE, "prerelease", enabled)

    async def check(self, *, requested: bool = False) -> ReleaseInfo | None:
        """One check. Returns the newer release (and publishes it) or ``None``.

        ``requested`` means the user asked, so the opt-out of automatic checks does not apply.
        Development checkouts never check.
        """
        if self.channel is InstallChannel.DEV or not (requested or self.enabled):
            return None
        self.last_error = None
        try:
            releases = await self._source.releases()
        except Exception as exc:
            self.last_error = str(exc) or type(exc).__name__
            _log.warning("update_check_failed", exc_info=True)
            return None
        running = _parse(self._current)
        candidates: list[tuple[Version, ReleaseInfo]] = []
        for release in releases:
            version = _parse(release.version)
            if version is None or (release.prerelease and not self.prerelease):
                continue
            if running is None or version > running:
                candidates.append((version, release))
        if not candidates:
            self._latest = None
            return None
        newest = max(candidates, key=lambda c: c[0])[1]
        if self._latest is None or self._latest.version != newest.version:
            self._latest = newest
            await self._bus.publish(UpdateAvailable(newest, self._current))
        return newest

    def start(self) -> None:
        """Check now and then on the configured interval."""
        if self._task is None:
            self._task = asyncio.create_task(self._loop())

    async def _loop(self) -> None:
        while True:
            await self.check()
            await asyncio.sleep(self.interval_seconds)

    async def stop(self) -> None:
        """Stop periodic checks."""
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
