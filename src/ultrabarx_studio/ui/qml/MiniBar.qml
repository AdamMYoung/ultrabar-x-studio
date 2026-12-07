import QtQuick

// A thumbnail of the bar: one cell per slot and control, lit where a setup fills it.
Row {
    id: mini
    property var preview: ({ "slots": [], "modules": [] })
    spacing: 2
    Accessible.ignored: true

    component Cell: Rectangle {
        property bool lit: false
        width: 12
        height: 12
        radius: 2
        color: lit ? Theme.accent : "#262a33"
    }
    component Housing: Aluminium {
        default property alias cells: row.data
        width: row.width + 6
        height: 18
        radius: 5
        Row {
            id: row
            anchors.centerIn: parent
            spacing: 2
        }
    }

    Component {
        id: moduleCells
        Housing {
            id: module
            required property var modelData
            Repeater {
                model: module.modelData.keys
                delegate: Cell {
                    required property bool modelData
                    lit: modelData
                }
            }
            Cell {
                visible: module.modelData.hasKnob
                radius: 6
                lit: module.modelData.knob
            }
        }
    }
    Repeater {
        model: mini.preview.modules.slice(0, mini.preview.coreIndex || 0)
        delegate: moduleCells
    }
    Housing {
        Repeater {
            model: mini.preview.slots
            delegate: Cell {
                required property bool modelData
                width: 28
                lit: modelData
            }
        }
    }
    Repeater {
        model: mini.preview.modules.slice(mini.preview.coreIndex || 0)
        delegate: moduleCells
    }
}
