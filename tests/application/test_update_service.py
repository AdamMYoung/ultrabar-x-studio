import asyncio

import pytest

from ultrabarx_studio.application.update_service import UpdateService
from ultrabarx_studio.domain.events import UpdateAvailable
from ultrabarx_studio.domain.models import ReleaseInfo


class FakeSource:
    def __init__(self, *releases, error=None):
        self.items, self.error, self.calls = list(releases), error, 0

    async def releases(self):
        self.calls += 1
        if self.error:
            raise self.error
        return self.items


def rel(version, pre=False):
    return ReleaseInfo(version, prerelease=pre)


@pytest.fixture
def seen(bus):
    events = []
    bus.subscribe(UpdateAvailable, events.append)
    return events


async def test_newer_release_is_announced_once(bus, settings, seen):
    service = UpdateService(FakeSource(rel("v0.3.0"), rel("0.2.0")), settings, bus, "0.2.0")
    assert (await service.check()).version == "v0.3.0"
    await service.check()
    assert len(seen) == 1 and seen[0].current == "0.2.0" and service.latest.version == "v0.3.0"


@pytest.mark.parametrize("current", ["0.2.0", "0.9.0", "weird"])
async def test_same_or_older_is_not_announced(bus, settings, seen, current):
    service = UpdateService(FakeSource(rel("0.2.0"), rel("bad")), settings, bus, current)
    result = await service.check()
    assert (result is None) is (current != "weird")
    assert len(seen) == (1 if current == "weird" else 0)
    if current != "weird":
        assert service.latest is None


async def test_prerelease_filtered_unless_opted_in(bus, settings, seen):
    service = UpdateService(FakeSource(rel("1.0.0rc1", pre=True)), settings, bus, "0.2.0")
    assert await service.check() is None
    settings.set("updates", "prerelease", True)
    assert (await service.check()).version == "1.0.0rc1"


async def test_failure_is_swallowed_and_opt_out_skips_source(bus, settings, seen):
    failing = FakeSource(error=RuntimeError("offline"))
    assert await UpdateService(failing, settings, bus, "0.1.0").check() is None
    off = FakeSource(rel("9.0.0"))
    settings.set("updates", "check", False)
    service = UpdateService(off, settings, bus, "0.1.0")
    assert await service.check() is None and off.calls == 0 and not service.enabled


@pytest.mark.parametrize(("value", "hours"), [(None, 24), (6, 6), (0, 24), ("x", 24)])
def test_interval_from_settings(bus, settings, value, hours):
    if value is not None:
        settings.set("updates", "interval_hours", value)
    assert UpdateService(FakeSource(), settings, bus, "0").interval_seconds == hours * 3600


async def test_periodic_loop_checks_and_stops(bus, settings):
    source = FakeSource()
    service = UpdateService(source, settings, bus, "0.1.0")
    settings.set("updates", "interval_hours", 0.00001)
    service.start()
    service.start()
    for _ in range(100):
        if source.calls >= 2:
            break
        await asyncio.sleep(0.01)
    assert source.calls >= 2
    await service.stop()
    await service.stop()


async def test_dev_checkouts_never_check(bus, settings, seen):
    from ultrabarx_studio.domain.models import InstallChannel

    source = FakeSource(rel("9.0.0"))
    service = UpdateService(source, settings, bus, "0.1.0", InstallChannel.DEV)
    assert await service.check() is None and source.calls == 0 and seen == []
