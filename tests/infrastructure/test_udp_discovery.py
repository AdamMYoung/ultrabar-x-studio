"""UDP discovery: strict parsing, and a stand-in Core on this computer."""

import asyncio
import json
import random
import socket
from types import SimpleNamespace

import pytest

from ultrabarx_studio.domain.errors import TransportError
from ultrabarx_studio.infrastructure.transport import discovery
from ultrabarx_studio.infrastructure.transport.discovery import (
    Targets,
    UdpDiscovery,
    local_targets,
    parse_reply,
)

# The shape a real Core sends, with a made-up serial and address.
REPLY = {
    "tcpPort": 7431,
    "ver": "1.0.9(9)",
    "ip": "10.9.9.9",
    "name": "ultrabar",
    "serialNo": "5000TEST0000",
}


def reply(**changes):
    return json.dumps(REPLY | changes).encode()


def test_a_reply_becomes_a_device_at_the_address_it_came_from():
    device = parse_reply(reply(), "192.168.1.20")
    assert (device.serial, device.address, device.version, device.name) == (
        "5000TEST0000",
        "192.168.1.20",  # not the "ip" the message claims
        "1.0.9(9)",
        "CoreBAR",
    )
    assert parse_reply(reply(ver="x" * 41), "192.168.1.20").version is None
    assert parse_reply(reply(ver="a\nb"), "192.168.1.20").version is None
    assert parse_reply(reply(ver=7), "192.168.1.20").version is None


@pytest.mark.parametrize(
    ("data", "address"),
    [
        (reply(), "8.8.8.8"),
        (reply(), "224.0.0.1"),
        (reply(), "not an address"),
        (b"discovery.ultrabar", "192.168.1.20"),
        (b"\xff\xfe", "192.168.1.20"),
        (b"[1]", "192.168.1.20"),
        (b"[" * 1000, "192.168.1.20"),
        (reply(name="other"), "192.168.1.20"),
        (reply(tcpPort=22), "192.168.1.20"),
        (reply(serialNo="a b"), "192.168.1.20"),
        (reply(serialNo=5), "192.168.1.20"),
        (reply(serialNo=""), "192.168.1.20"),
        (reply(pad="x" * 2000), "192.168.1.20"),
    ],
)
def test_anything_else_is_ignored(data, address):
    assert parse_reply(data, address) is None


def test_random_bytes_never_raise():
    source = random.Random(1)  # noqa: S311 - repeatable test input, not security
    valid = reply()
    for _ in range(3000):
        mangled = bytearray(valid)
        for _ in range(source.randint(1, 6)):
            mangled[source.randrange(len(mangled))] = source.randrange(256)
        parse_reply(bytes(mangled), "192.168.1.20")
        parse_reply(source.randbytes(source.randint(0, 64)), "192.168.1.20")


class FakeCore(asyncio.DatagramProtocol):
    def __init__(self, answers):
        self.answers, self.requests = answers, []

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        self.requests.append(data)
        for answer in self.answers:
            self.transport.sendto(answer, addr)


@pytest.fixture
async def core():
    loop = asyncio.get_running_loop()
    transport, fake = await loop.create_datagram_endpoint(
        lambda: FakeCore([reply(), b"junk"]), local_addr=("127.0.0.1", 0)
    )
    yield fake, transport.get_extra_info("sockname")[1]
    transport.close()


async def test_broadcast_answers_are_collected_once(core):
    fake, port = core
    found = await UdpDiscovery(lambda: Targets(("127.0.0.1",), ("127.0.0.1",)), port).discover(0.2)
    assert [d.serial for d in found] == ["5000TEST0000"]
    assert fake.requests == [b"discovery.ultrabar"] * 2  # no sweep after an answer


async def test_each_address_is_asked_when_broadcast_is_silent(core):
    fake, port = core
    found = await UdpDiscovery(lambda: Targets((), ("127.0.0.1",)), port).discover(0.2)
    assert len(found) == 1 and len(fake.requests) == 1


async def test_replies_from_another_port_and_failed_sends_are_ignored(core):
    _, port = core
    collector = discovery._Collector(port)
    collector.datagram_received(reply(), ("192.168.1.20", port + 1))
    collector.error_received(OSError("unreachable"))
    assert collector.found == {}


async def test_a_flood_of_replies_is_capped():
    collector = discovery._Collector(1)
    for number in range(100):
        collector.datagram_received(reply(serialNo=f"S{number}"), ("192.168.1.20", 1))
    assert len(collector.found) == discovery.MAX_DEVICES


async def test_no_socket_is_reported_as_a_transport_error(monkeypatch):
    async def refuse(*args, **kwargs):
        raise OSError("denied")

    monkeypatch.setattr(asyncio.get_running_loop(), "create_datagram_endpoint", refuse)
    with pytest.raises(TransportError, match="denied"):
        await UdpDiscovery(lambda: Targets(())).discover(0.1)


def test_local_targets_cover_each_private_network_within_limits(monkeypatch):
    def address(ip, broadcast=None, family=socket.AF_INET):
        return SimpleNamespace(family=family, address=ip, broadcast=broadcast)

    interfaces = {
        "lo": [address("127.0.0.1")],
        "wifi": [address("192.168.1.5", "192.168.1.255"), address("fe80::1", family=0)],
        "big": [address("10.0.3.7", "10.255.255.255"), address("10.0.3.8")],
        "public": [address("8.8.4.4", "8.8.4.255")],
        "auto": [address("169.254.2.2")],
        "down": [address("192.168.7.2", "192.168.7.255")],
        "vpn": [address("172.16.0.2")],
        "four": [address("192.168.2.2")],
        "five": [address("192.168.3.2")],
    }
    stats = {name: SimpleNamespace(isup=name != "down") for name in interfaces}
    monkeypatch.setattr(discovery.psutil, "net_if_addrs", lambda: interfaces)
    monkeypatch.setattr(discovery.psutil, "net_if_stats", lambda: stats)
    targets = local_targets()
    assert targets.broadcasts == ("255.255.255.255", "192.168.1.255", "10.255.255.255")
    assert "192.168.1.5" not in targets.hosts and "10.0.3.200" in targets.hosts
    assert "192.168.3.9" not in targets.hosts  # only four networks are swept
    assert len(targets.hosts) <= 4 * 254
