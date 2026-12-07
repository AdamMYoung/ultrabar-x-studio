import QtQuick
import QtQuick.Controls

// A small tab switch. `options` is [{id, label}].
UCard {
    id: segmented
    property var options: []
    property string current: ""
    signal picked(string id)
    radius: 12
    implicitHeight: 38
    implicitWidth: row.implicitWidth + 8

    Row {
        id: row
        anchors.fill: parent
        anchors.margins: 4
        spacing: 2
        Repeater {
            model: segmented.options
            delegate: Button {
                required property var modelData
                height: row.height
                flat: true
                checked: segmented.current === modelData.id
                text: modelData.label
                onClicked: segmented.picked(modelData.id)
            }
        }
    }
}
