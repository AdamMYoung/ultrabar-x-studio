from ultrabarx_studio.domain.events import DeviceDisconnected, DomainEvent


async def test_handlers_receive_events_and_base_type_subscribers_too(bus):
    seen: list[object] = []
    bus.subscribe(DeviceDisconnected, lambda e: seen.append(("exact", e.serial)))
    bus.subscribe(DomainEvent, lambda e: seen.append(("base", type(e).__name__)))
    await bus.publish(DeviceDisconnected("X"))
    assert seen == [("exact", "X"), ("base", "DeviceDisconnected")]


async def test_async_handlers_are_awaited(bus):
    seen = []

    async def handler(event):
        seen.append(event.serial)

    bus.subscribe(DeviceDisconnected, handler)
    await bus.publish(DeviceDisconnected("A"))
    assert seen == ["A"]


async def test_unsubscribe_stops_delivery(bus):
    seen = []
    off = bus.subscribe(DeviceDisconnected, lambda e: seen.append(e))
    off()
    off()  # idempotent
    await bus.publish(DeviceDisconnected("A"))
    assert seen == []


async def test_failing_handler_does_not_block_others(bus):
    seen = []

    def boom(_):
        raise RuntimeError

    bus.subscribe(DeviceDisconnected, boom)
    bus.subscribe(DeviceDisconnected, lambda e: seen.append(e.serial))
    await bus.publish(DeviceDisconnected("A"))
    assert seen == ["A"]
