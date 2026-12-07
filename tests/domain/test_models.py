from ultrabarx_studio.domain.models import CoreCommand, CoreCommandKind, MetricSample, ModuleKind


def test_metric_sample_defaults_to_utc_now():
    sample = MetricSample("cpu.usage", 1.0, "%")
    assert sample.taken_at.tzinfo is not None


def test_enums_serialise_as_strings():
    assert ModuleKind.DOT_KEY == "dot_key"
    assert CoreCommand(CoreCommandKind.WAKE_SCREEN).argument is None


def test_every_kind_has_capabilities():
    from ultrabarx_studio.domain.models import MODULE_CAPABILITIES

    assert set(MODULE_CAPABILITIES) == set(ModuleKind)


def test_module_capabilities_and_product_id_lookup():
    from ultrabarx_studio.domain.models import Module, kind_for_product_id

    assert Module("s", ModuleKind.KNOB_KEY).capabilities.has_knob
    assert Module("s", ModuleKind.DOT_KEY).capabilities.buttons == 3
    assert kind_for_product_id(1, {1: ModuleKind.DOT_KEY}) == ModuleKind.DOT_KEY
    assert kind_for_product_id(999) == ModuleKind.UNKNOWN


def test_controls_follow_module_capabilities():
    from ultrabarx_studio.domain.models import InputKind, ModuleKind, controls_for

    assert list(controls_for(ModuleKind.DOT_KEY)) == ["key1", "key2", "key3"]
    knob = controls_for(ModuleKind.KNOB_KEY)["knob"]
    assert knob == (InputKind.TURN_CW, InputKind.TURN_CCW)  # the dial does not click
    assert controls_for(ModuleKind.SENSE_CUBE) == {}
