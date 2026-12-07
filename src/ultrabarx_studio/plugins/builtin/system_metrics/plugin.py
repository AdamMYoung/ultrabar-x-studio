"""System metrics plugin."""

from __future__ import annotations

import contextlib
import os
from collections.abc import Mapping
from pathlib import Path

import psutil

from ultrabarx_studio.domain.models import MetricSample
from ultrabarx_studio.plugins.api import Capability, Plugin, PluginContext, PluginManifest
from ultrabarx_studio.plugins.builtin.system_metrics.gpu import (
    next_gpu_index,
    read_amd,
    read_cpu_temperature,
    read_nvidia,
)


def default_disk_path(environ: Mapping[str, str] = os.environ) -> str:
    """A folder on the drive that holds the user's files.

    Not the filesystem root: on image-based Linux (Bazzite) that is a small read-only image
    which is always full. Inside Flatpak the home folder is a RAM disk, but the app's data
    folder is on the real drive.
    """
    if "FLATPAK_ID" in environ and environ.get("XDG_DATA_HOME"):
        return environ["XDG_DATA_HOME"]
    return str(Path.home())


class SystemMetricsSource:
    """Reads CPU, memory, one drive, plus GPU and temperatures where the hardware exposes them."""

    id = "system"

    def __init__(self, disk_path: str | None = None) -> None:
        """Create a source; ``disk_path`` defaults to :func:`default_disk_path`."""
        self._disk_path = disk_path or default_disk_path()

    async def sample(self) -> list[MetricSample]:
        """Take one reading of every metric."""
        samples = [
            MetricSample("cpu.usage", psutil.cpu_percent(interval=None), "%"),
            MetricSample("memory.usage", psutil.virtual_memory().percent, "%"),
        ]
        with contextlib.suppress(OSError):  # drive unavailable: omitted, never raises
            usage = psutil.disk_usage(self._disk_path).percent
            samples.append(MetricSample("disk.usage", usage, "%"))
        samples.extend(read_cpu_temperature())
        amd = read_amd()
        samples.extend(amd)
        samples.extend(read_nvidia(first=next_gpu_index(amd)))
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
