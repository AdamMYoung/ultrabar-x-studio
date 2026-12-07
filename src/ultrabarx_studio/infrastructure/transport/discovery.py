"""Finds Cores on the local network over UDP (see ``docs/protocols.md``).

Anyone on the network can send a reply, so a result is only a hint about where to connect:
it is parsed strictly, takes its address from the packet rather than the message, and proves
nothing about the sender.
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import socket
from collections.abc import Callable
from dataclasses import dataclass

import psutil
import structlog

from ultrabarx_studio.domain.errors import TransportError
from ultrabarx_studio.domain.models import DeviceInfo

PORT = 5319
REQUEST = b"discovery.ultrabar"
SERVICE_PORT = 7431
MAX_REPLY = 1024
MAX_DEVICES = 32
MAX_SWEPT_NETWORKS = 4
_SERIAL = re.compile(r"[A-Za-z0-9_-]{1,64}")
_log = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class Targets:
    """Where to send the request."""

    broadcasts: tuple[str, ...]
    hosts: tuple[str, ...] = ()
    """Individual addresses, tried only when no broadcast is answered."""


def local_targets() -> Targets:
    """Broadcast addresses of this computer's private IPv4 networks, plus a bounded sweep."""
    broadcasts = ["255.255.255.255"]
    hosts: list[str] = []
    swept: set[ipaddress.IPv4Network] = set()
    up = {name for name, stats in psutil.net_if_stats().items() if stats.isup}
    for name, addresses in psutil.net_if_addrs().items():
        for entry in addresses:
            if name not in up or entry.family != socket.AF_INET:
                continue
            own = ipaddress.IPv4Address(entry.address)
            if not own.is_private or own.is_loopback or own.is_link_local:
                continue
            if entry.broadcast:
                broadcasts.append(entry.broadcast)
            # Never more than the 254 addresses around our own, whatever the netmask says.
            network = ipaddress.IPv4Network(f"{own}/24", strict=False)
            if network not in swept and len(swept) < MAX_SWEPT_NETWORKS:
                swept.add(network)
                hosts += [str(h) for h in network.hosts() if h != own]
    return Targets(tuple(dict.fromkeys(broadcasts)), tuple(hosts))


def parse_reply(data: bytes, address: str) -> DeviceInfo | None:
    """The device a reply from ``address`` describes, or ``None`` if it is not a valid one."""
    try:
        source = ipaddress.IPv4Address(address)
        if not source.is_private or source.is_multicast or len(data) > MAX_REPLY:
            return None
        message = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError):
        return None
    if not isinstance(message, dict) or message.get("name") != "ultrabar":
        return None
    if message.get("tcpPort") != SERVICE_PORT:
        return None
    serial = message.get("serialNo")
    if not isinstance(serial, str) or not _SERIAL.fullmatch(serial):
        return None
    version = message.get("ver")
    usable = isinstance(version, str) and 0 < len(version) <= 40 and version.isprintable()
    return DeviceInfo(serial, address, version=version if usable else None)


class _Collector(asyncio.DatagramProtocol):
    def __init__(self, port: int) -> None:
        self.port = port
        self.found: dict[str, DeviceInfo] = {}

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        if addr[1] != self.port or len(self.found) >= MAX_DEVICES:
            return
        device = parse_reply(data, addr[0])
        if device is not None:
            self.found.setdefault(device.serial, device)

    def error_received(self, exc: Exception) -> None:
        # One unreachable network must not stop the search on the others.
        _log.debug("discovery_send_failed", error=str(exc))


class UdpDiscovery:
    """:class:`~ultrabarx_studio.domain.ports.DeviceDiscovery` over UDP broadcast."""

    def __init__(self, targets: Callable[[], Targets] = local_targets, port: int = PORT) -> None:
        """``targets`` and ``port`` are replaceable so tests stay on this computer."""
        self._targets = targets
        self._port = port

    async def discover(self, timeout: float = 3.0) -> list[DeviceInfo]:
        """Broadcast; if nothing answers in half the time, ask each address in turn."""
        targets = self._targets()
        loop = asyncio.get_running_loop()
        try:
            transport, collector = await loop.create_datagram_endpoint(
                lambda: _Collector(self._port),
                local_addr=("0.0.0.0", 0),  # noqa: S104 - replies may arrive on any interface
                allow_broadcast=True,
            )
        except OSError as exc:
            raise TransportError(f"Could not search the network: {exc}") from exc
        try:
            # Sent twice: a single UDP packet is easily lost on Wi-Fi.
            for _ in range(2):
                for address in targets.broadcasts:
                    transport.sendto(REQUEST, (address, self._port))
                await asyncio.sleep(timeout / 4)
            if not collector.found:
                for address in targets.hosts:
                    transport.sendto(REQUEST, (address, self._port))
                    await asyncio.sleep(0)
            await asyncio.sleep(timeout / 2)
        finally:
            transport.close()
        return list(collector.found.values())
