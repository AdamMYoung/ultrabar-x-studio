"""Names shown to people, shared by every page."""

from __future__ import annotations

from PySide6.QtCore import QT_TRANSLATE_NOOP, QCoreApplication

from ultrabarx_studio.domain.metric_names import BUILTIN_NAMES, builtin_metric, metric_name
from ultrabarx_studio.domain.models import ModuleKind

_METRICS = (
    QT_TRANSLATE_NOOP("MetricNames", "CPU usage"),
    QT_TRANSLATE_NOOP("MetricNames", "CPU temperature"),
    QT_TRANSLATE_NOOP("MetricNames", "Memory usage"),
    QT_TRANSLATE_NOOP("MetricNames", "Disk usage"),
    QT_TRANSLATE_NOOP("MetricNames", "GPU {} usage"),
    QT_TRANSLATE_NOOP("MetricNames", "GPU {} memory"),
    QT_TRANSLATE_NOOP("MetricNames", "GPU {} temperature"),
    QT_TRANSLATE_NOOP("MetricNames", "Clock"),
    QT_TRANSLATE_NOOP("MetricNames", "Clock and date"),
)
assert set(_METRICS) == set(BUILTIN_NAMES.values())  # noqa: S101 - kept in step

_MODULES = {
    ModuleKind.DOT_KEY: "DotKey",
    ModuleKind.KNOB_KEY: "KnobKey",
    ModuleKind.VIVO_CUBE: "VivoCube",
    ModuleKind.SENSE_CUBE: "SenseCube",
}


def module_name(kind: ModuleKind) -> str:
    """The product name where there is one, else the kind in words."""
    return _MODULES.get(kind, kind.value.replace("_", " ").capitalize())


def reading_name(key: str, supplied: str = "") -> str:
    """The name of a metric reading in the user's language where Studio knows it."""
    builtin = builtin_metric(key)
    if builtin is None:
        return metric_name(key, supplied)
    template, number = builtin
    return QCoreApplication.translate("MetricNames", template).format(number)
