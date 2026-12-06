from ultrabarx_studio.domain.models import CoreCommand, CoreCommandKind, MetricSample, ModuleKind


def test_metric_sample_defaults_to_utc_now():
    sample = MetricSample("cpu.usage", 1.0, "%")
    assert sample.taken_at.tzinfo is not None


def test_enums_serialise_as_strings():
    assert ModuleKind.DOT_KEY == "dot_key"
    assert CoreCommand(CoreCommandKind.WAKE_SCREEN).argument is None
