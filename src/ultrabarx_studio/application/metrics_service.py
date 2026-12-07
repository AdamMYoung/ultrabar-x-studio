"""Polls registered metric sources and publishes their samples."""

from __future__ import annotations

import asyncio
import contextlib
from collections import deque

import structlog

from ultrabarx_studio.domain.events import MetricsSampled
from ultrabarx_studio.domain.models import MetricSample
from ultrabarx_studio.domain.ports import EventBus, MetricSource

_log = structlog.get_logger(__name__)

HISTORY = 60
"""Readings kept per metric (two minutes at the default interval)."""


class MetricRegistry:
    """Holds every metric source contributed by plugins."""

    def __init__(self) -> None:
        """Create an empty registry."""
        self._sources: dict[str, MetricSource] = {}
        self._owners: dict[str, str] = {}

    def register(self, source: MetricSource, owner: str = "") -> None:
        """Add ``source``; ids must be unique. ``owner`` is the registering plugin's id."""
        if source.id in self._sources:
            raise ValueError(f"Metric source already registered: {source.id}")
        self._sources[source.id] = source
        self._owners[source.id] = owner

    def owner_of(self, source_id: str) -> str:
        """Plugin that registered the source, or ``""``."""
        return self._owners.get(source_id, "")

    def all(self) -> list[MetricSource]:
        """Every registered source."""
        return list(self._sources.values())


class MetricsService:
    """Samples every source on an interval and keeps the latest values."""

    def __init__(self, registry: MetricRegistry, bus: EventBus, interval: float = 2.0) -> None:
        """Create the service; call :meth:`start` to begin polling."""
        self._registry = registry
        self._bus = bus
        self._interval = interval
        self._latest: dict[str, MetricSample] = {}
        self._history: dict[str, deque[float]] = {}
        self._origins: dict[str, str] = {}
        self._task: asyncio.Task[None] | None = None

    @property
    def latest(self) -> dict[str, MetricSample]:
        """Most recent sample per metric key."""
        return dict(self._latest)

    def history(self, key: str) -> list[float]:
        """Recent values of a metric, oldest first (at most :data:`HISTORY`)."""
        return list(self._history.get(key, ()))

    def origin(self, key: str) -> str:
        """Plugin whose source last reported ``key``, or ``""``."""
        return self._origins.get(key, "")

    async def sample_once(self) -> list[MetricSample]:
        """Poll every source once; a failing source is logged and skipped."""
        samples: list[MetricSample] = []
        for source in self._registry.all():
            try:
                found = await source.sample()
                owner = self._registry.owner_of(source.id)
                self._origins.update({s.key: owner for s in found})
                samples.extend(found)
            except Exception:
                _log.exception("metric_source_failed", source=source.id)
        for sample in samples:
            self._latest[sample.key] = sample
            self._history.setdefault(sample.key, deque(maxlen=HISTORY)).append(sample.value)
        if samples:
            await self._bus.publish(MetricsSampled(tuple(samples)))
        return samples

    def start(self) -> None:
        """Begin polling in the background."""
        if self._task is None:
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        """Stop polling."""
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    async def _loop(self) -> None:
        while True:
            await self.sample_once()
            await asyncio.sleep(self._interval)
