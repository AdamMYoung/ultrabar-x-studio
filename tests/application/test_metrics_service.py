import asyncio

import pytest

from ultrabarx_studio.application.metrics_service import MetricRegistry, MetricsService
from ultrabarx_studio.domain.events import MetricsSampled
from ultrabarx_studio.domain.models import MetricSample


class Source:
    def __init__(self, id, fail=False):
        self.id, self.fail = id, fail

    async def sample(self):
        if self.fail:
            raise RuntimeError
        return [MetricSample(f"{self.id}.v", 1.0)]


def test_registry_rejects_duplicates():
    registry = MetricRegistry()
    registry.register(Source("a"))
    with pytest.raises(ValueError, match="already"):
        registry.register(Source("a"))


async def test_sample_once_skips_failing_sources_and_publishes(bus):
    registry = MetricRegistry()
    registry.register(Source("good"))
    registry.register(Source("bad", fail=True))
    published = []
    bus.subscribe(MetricsSampled, published.append)
    service = MetricsService(registry, bus)
    samples = await service.sample_once()
    assert [s.key for s in samples] == ["good.v"]
    assert list(service.latest) == ["good.v"] and len(published) == 1


async def test_no_samples_publishes_nothing(bus):
    published = []
    bus.subscribe(MetricsSampled, published.append)
    await MetricsService(MetricRegistry(), bus).sample_once()
    assert published == []


async def test_start_stop_polls_in_background(bus):
    registry = MetricRegistry()
    registry.register(Source("a"))
    service = MetricsService(registry, bus, interval=0.01)
    service.start()
    service.start()  # idempotent
    await asyncio.sleep(0.05)
    await service.stop()
    await service.stop()
    assert "a.v" in service.latest
