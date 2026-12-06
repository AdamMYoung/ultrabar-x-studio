"""System metrics plugin."""

from __future__ import annotations

import contextlib

import psutil

from ultrabarx_studio.domain.models import MetricSample
from ultrabarx_studio.plugins.api import Capability, Plugin, PluginContext, PluginManifest
from ultrabarx_studio.plugins.builtin.system_metrics.gpu import (
    read_amd,
    read_cpu_temperature,
    read_nvidia,
)


class SystemMetricsSource:
    """Reads CPU, memory, one drive, plus GPU and temperatures where the hardware exposes them."""

    id = "system"

    def __init__(self, disk_path: str | None = None) -> None:
        """Create a source; ``disk_path`` defaults to the filesystem root."""
        import os

        self._disk_path = disk_path or os.path.abspath(os.sep)

    async def sample(self) -> list[MetricSample]:
        """Take one reading of every metric."""
        samples = [
            MetricSample("cpu.usage", psutil.cpu_percent(interval=None), "%"),
            MetricSample("memory.usage", psutil.virtual_memory().percent, "%"),
        ]
        with contextlib.suppress(OSError):  # drive unavailable: omitted, never raises
            usage = psutil.disk_usage(self._disk_path).percent
            samples.append(MetricSample("disk.usage", usage, "%"))
        for reader in (read_cpu_temperature, read_amd, read_nvidia):
            samples.extend(reader())
        return samples


class SystemMetricsPlugin(Plugin):
    """Contributes :class:`SystemMetricsSource`."""

    manifest = PluginManifest(
        id="system_metrics",
        name="System metrics",
        version="0.1.0",
        description="CPU, memory and disk usage of this computer.",
        capabilities=frozenset({Capability.METRICS}),
    )

    async def start(self, ctx: PluginContext) -> None:
        """Register the source."""
        ctx.register_metric_source(SystemMetricsSource())
