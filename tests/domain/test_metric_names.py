import pytest

from ultrabarx_studio.domain.metric_names import MAX_NAME, builtin_metric, metric_name


@pytest.mark.parametrize(
    ("key", "supplied", "name"),
    [
        ("cpu.usage", "", "CPU usage"),
        ("memory.usage", "Something else", "Memory usage"),  # built-in names are not replaced
        ("gpu0.temperature", "", "GPU 1 temperature"),
        ("gpu1.temperature", "", "GPU 2 temperature"),
        ("gpu.usage", "", "GPU usage"),
        ("gpu0.clock", "", "Gpu0 clock"),
        ("fan.case_front", "", "Fan case front"),
        ("fan.1", "  Front\n fan  ", "Front fan"),
        ("x.y", "<img src='http://x'>", "img src='http://x'"),
        ("x.y", "<<>>", "X y"),
        ("ssd.temp", "", "SSD temp"),
        ("...", "", "..."),
    ],
)
def test_names(key, supplied, name):
    assert metric_name(key, supplied) == name


def test_long_supplied_names_are_cut_and_unknown_keys_are_not_built_in():
    assert len(metric_name("a.b", "x" * 500)) == MAX_NAME
    assert builtin_metric("weather.outside") is None
