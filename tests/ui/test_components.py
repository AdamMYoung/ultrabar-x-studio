"""Every design-system building block must instantiate without QML errors."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QUrl
from PySide6.QtQml import QQmlComponent, QQmlEngine

from ultrabarx_studio.ui.qml_app import QML_DIR, apply_design

SOURCES = {
    "text": 'UText { role: "title"; text: "x" }',
    "label": 'SectionLabel { text: "x" }',
    "card": "UCard {}",
    "pill": 'Pill { text: "x"; tone: "accent" }',
    "dot": "StatusDot { pulsing: true }",
    "rise": "Rise { Item {} }",
    "controls": """Column {
        Button { text: "x"; highlighted: true }
        TextField { placeholderText: "x" }
        ComboBox { model: ["a", "b"] }
        CheckBox { text: "x"; checked: true }
        Switch { text: "x" }
        SpinBox {}
    }""",
}


@pytest.mark.parametrize("name", SOURCES)
def test_component_instantiates(qapp, name):
    apply_design()
    engine = QQmlEngine()
    engine.addImportPath(str(QML_DIR))
    component = QQmlComponent(engine)
    source = f'import QtQuick\nimport QtQuick.Controls\nimport "."\n{SOURCES[name]}'
    component.setData(source.encode(), QUrl.fromLocalFile(str(QML_DIR / f"_{name}.qml")))
    item = component.create()
    assert item is not None, component.errorString()
    item.deleteLater()


def test_reduced_motion_stops_every_duration(qapp):
    apply_design()
    engine = QQmlEngine()
    component = QQmlComponent(engine)
    source = """import QtQuick
import "."
QtObject {
    property var normal
    property var reduced
    Component.onCompleted: {
        normal = [Theme.animationMs, Theme.riseMs]
        Theme.reduceMotion = true
        reduced = [Theme.animationMs, Theme.riseMs]
        Theme.reduceMotion = false
    }
}"""
    component.setData(source.encode(), QUrl.fromLocalFile(str(QML_DIR / "_motion.qml")))
    probe = component.create()
    assert probe is not None, component.errorString()
    assert probe.property("normal").toVariant() == [350, 450]
    assert probe.property("reduced").toVariant() == [0, 0]
    probe.deleteLater()
