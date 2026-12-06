from types import SimpleNamespace

from ultrabarx_studio.plugins.builtin.system_metrics import SystemMetricsSource
from ultrabarx_studio.plugins.builtin.system_metrics.gpu import (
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
