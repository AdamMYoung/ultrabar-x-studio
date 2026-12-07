"""GPU and temperature readers. Every reader returns ``[]`` when its sensor is unavailable."""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import Any

from ultrabarx_studio.domain.models import MetricSample

DRM_ROOT = Path("/sys/class/drm")
_AMD_VENDOR = "0x1002"


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def read_amd(root: Path = DRM_ROOT) -> list[MetricSample]:
    """AMD GPU load, VRAM and temperature from the amdgpu sysfs files (Linux)."""
    samples: list[MetricSample] = []
    cards = sorted(p for p in root.glob("card[0-9]*") if p.name[4:].isdigit())
    index = 0
    for card in cards:
        device = card / "device"
        if _read(device / "vendor") != _AMD_VENDOR:
            continue
        prefix = f"gpu{index}"
        index += 1
        busy = _read(device / "gpu_busy_percent")
        if busy is not None and busy.isdigit():
            samples.append(MetricSample(f"{prefix}.usage", float(busy), "%"))
        used, total = _read(device / "mem_info_vram_used"), _read(device / "mem_info_vram_total")
        if used and total and used.isdigit() and total.isdigit() and int(total) > 0:
            samples.append(MetricSample(f"{prefix}.memory", int(used) / int(total) * 100, "%"))
        for temp in sorted(device.glob("hwmon/hwmon*/temp1_input")):
            raw = _read(temp)
            if raw is not None and raw.lstrip("-").isdigit():
                samples.append(MetricSample(f"{prefix}.temperature", int(raw) / 1000, "°C"))
                break
    return samples


def next_gpu_index(samples: list[MetricSample]) -> int:
    """The first ``gpuN`` number not used by ``samples``, so two vendors never share a key."""
    used = [int(s.key.split(".")[0].removeprefix("gpu")) for s in samples]
    return max(used, default=-1) + 1


def read_nvidia(nvml: Any | None = None, first: int = 0) -> list[MetricSample]:
    """NVIDIA GPU load, VRAM and temperature through NVML (``nvidia-ml-py``), if installed.

    Cards are numbered from ``first``.
    """
    if nvml is None:
        try:
            import pynvml as nvml  # ty: ignore[unresolved-import]
        except ImportError:
            return []
    samples: list[MetricSample] = []
    try:
        nvml.nvmlInit()
    except Exception:
        return []
    try:
        for i in range(nvml.nvmlDeviceGetCount()):
            handle = nvml.nvmlDeviceGetHandleByIndex(i)
            prefix = f"gpu{first + i}"
            with contextlib.suppress(Exception):
                samples.append(
                    MetricSample(
                        f"{prefix}.usage",
                        float(nvml.nvmlDeviceGetUtilizationRates(handle).gpu),
                        "%",
                    )
                )
            with contextlib.suppress(Exception):
                mem = nvml.nvmlDeviceGetMemoryInfo(handle)
                samples.append(MetricSample(f"{prefix}.memory", mem.used / mem.total * 100, "%"))
            with contextlib.suppress(Exception):
                temp = nvml.nvmlDeviceGetTemperature(
                    handle, getattr(nvml, "NVML_TEMPERATURE_GPU", 0)
                )
                samples.append(MetricSample(f"{prefix}.temperature", float(temp), "°C"))
    except Exception:
        return samples
    finally:
        with contextlib.suppress(Exception):
            nvml.nvmlShutdown()
    return samples


def read_cpu_temperature(sensors: Any | None = None) -> list[MetricSample]:
    """CPU package temperature from psutil sensors (not available on every OS)."""
    if sensors is None:
        import psutil

        sensors = getattr(psutil, "sensors_temperatures", None)
    if sensors is None:  # pragma: no cover - platforms without psutil temperature support
        return []
    try:
        groups = sensors()
    except Exception:
        return []
    for name in ("coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz"):
        entries = groups.get(name)
        if entries:
            return [MetricSample("cpu.temperature", float(entries[0].current), "°C")]
    return []
