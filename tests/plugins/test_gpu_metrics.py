from pathlib import Path
from types import SimpleNamespace

from ultrabarx_studio.domain.models import MetricSample
from ultrabarx_studio.plugins.builtin.system_metrics import SystemMetricsSource, plugin
from ultrabarx_studio.plugins.builtin.system_metrics.gpu import (
    next_gpu_index,
    read_amd,
    read_cpu_temperature,
    read_nvidia,
)


def make_card(root, name, vendor, **files):
    device = root / name / "device"
    (device / "hwmon" / "hwmon3").mkdir(parents=True)
    (device / "vendor").write_text(vendor)
    for key, value in files.items():
        target = device / "hwmon" / "hwmon3" / "temp1_input" if key == "temp" else device / key
        target.write_text(value)


def test_amd_fixture_reports_usage_memory_temperature(tmp_path):
    make_card(
        tmp_path,
        "card0",
        "0x1002",
        gpu_busy_percent="37\n",
        mem_info_vram_used="2147483648",
        mem_info_vram_total="8589934592",
        temp="61000",
    )
    make_card(tmp_path, "card1", "0x10de", gpu_busy_percent="99")  # not AMD: ignored
    (tmp_path / "card0-DP-1").mkdir()
    got = {s.key: s.value for s in read_amd(tmp_path)}
    assert got == {"gpu0.usage": 37.0, "gpu0.memory": 25.0, "gpu0.temperature": 61.0}


def test_amd_missing_or_garbled_files_degrade(tmp_path):
    assert read_amd(tmp_path / "nowhere") == []
    (tmp_path / "card7").mkdir()  # no vendor file at all
    assert read_amd(tmp_path) == []
    make_card(
        tmp_path,
        "card0",
        "0x1002",
        gpu_busy_percent="n/a",
        mem_info_vram_total="0",
        mem_info_vram_used="1",
        temp="x",
    )
    assert read_amd(tmp_path) == []


class FakeNvml:
    NVML_TEMPERATURE_GPU = 0

    def __init__(self, fail_init=False):
        self.fail_init = fail_init
        self.shut = False

    def nvmlInit(self):
        if self.fail_init:
            raise RuntimeError("no driver")

    def nvmlShutdown(self):
        self.shut = True

    def nvmlDeviceGetCount(self):
        return 1

    def nvmlDeviceGetHandleByIndex(self, i):
        return i

    def nvmlDeviceGetUtilizationRates(self, h):
        return SimpleNamespace(gpu=55)

    def nvmlDeviceGetMemoryInfo(self, h):
        return SimpleNamespace(used=1, total=4)

    def nvmlDeviceGetTemperature(self, h, kind):
        return 70


def test_nvidia_with_fake_nvml():
    nvml = FakeNvml()
    got = {s.key: s.value for s in read_nvidia(nvml)}
    assert got == {"gpu0.usage": 55.0, "gpu0.memory": 25.0, "gpu0.temperature": 70.0}
    assert nvml.shut


def test_nvidia_unavailable_degrades():
    assert read_nvidia(FakeNvml(fail_init=True)) == []

    class Broken(FakeNvml):
        def nvmlDeviceGetCount(self):
            raise RuntimeError

    assert read_nvidia(Broken()) == []

    class PartlyBroken(FakeNvml):
        def nvmlDeviceGetMemoryInfo(self, h):
            raise RuntimeError

    assert {s.key for s in read_nvidia(PartlyBroken())} == {"gpu0.usage", "gpu0.temperature"}
    read_nvidia()  # real import path: absent module or no driver must not raise


def test_cpu_temperature_sources():
    entry = SimpleNamespace(current=48.5)
    assert read_cpu_temperature(lambda: {"k10temp": [entry]})[0].value == 48.5
    assert read_cpu_temperature(lambda: {}) == []

    def boom():
        raise OSError

    assert read_cpu_temperature(boom) == []
    assert read_cpu_temperature(None) is not None  # real psutil, any platform


async def test_source_survives_missing_drive():
    samples = await SystemMetricsSource("/definitely/not/a/real/path").sample()
    assert {s.key for s in samples} >= {"cpu.usage", "memory.usage"}
    assert "disk.usage" not in {s.key for s in samples}


def test_two_vendors_never_share_a_gpu_number():
    amd = [MetricSample("gpu0.usage", 1.0, "%"), MetricSample("gpu1.temperature", 2.0, "°C")]
    assert next_gpu_index([]) == 0 and next_gpu_index(amd) == 2


async def test_source_numbers_nvidia_after_amd(monkeypatch):
    firsts = []

    def nvidia(first=0):
        firsts.append(first)
        return [MetricSample(f"gpu{first}.usage", 2.0, "%")]

    monkeypatch.setattr(plugin, "read_amd", lambda: [MetricSample("gpu0.usage", 1.0, "%")])
    monkeypatch.setattr(plugin, "read_nvidia", nvidia)
    keys = [s.key for s in await plugin.SystemMetricsSource().sample()]
    assert firsts == [1] and keys.count("gpu0.usage") == 1 and "gpu1.usage" in keys


def test_disk_usage_measures_the_drive_with_the_users_files():
    assert plugin.default_disk_path({}) == str(Path.home())
    sandbox = {"FLATPAK_ID": "x", "XDG_DATA_HOME": "/home/u/.var/app/x/data"}
    assert plugin.default_disk_path(sandbox) == sandbox["XDG_DATA_HOME"]
    assert plugin.default_disk_path({"FLATPAK_ID": "x"}) == str(Path.home())
