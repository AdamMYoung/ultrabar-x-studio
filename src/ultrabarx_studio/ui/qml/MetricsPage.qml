import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: Theme.spacing
        Text { text: qsTr("Metrics"); color: Theme.text; font.pixelSize: 30; font.weight: Font.DemiBold }
        RowLayout {
            Text { text: qsTr("Highlight CPU at or above"); color: Theme.textMuted }
            SpinBox {
                objectName: "cpuThreshold"
                from: 1
                to: 100
                value: studio.cpuThreshold
                editable: true
                onValueModified: studio.setCpuThreshold(value)
                Accessible.name: qsTr("CPU alert percentage")
            }
        }
        GridView {
            objectName: "metricList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            model: studio.metrics
            cellWidth: 232
            cellHeight: 150
            clip: true
            delegate: Rectangle {
                required property var modelData
                width: 220
                height: 138
                radius: Theme.radius
                color: Theme.surface
                border.width: modelData.alert ? 2 : 1
                border.color: modelData.alert ? Theme.warn : Theme.border
                Accessible.name: modelData.alert
                                 ? qsTr("%1 %2, above threshold").arg(modelData.key).arg(modelData.value)
                                 : qsTr("%1 %2").arg(modelData.key).arg(modelData.value)
                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 12
                    spacing: 4
                    Text { text: modelData.key; color: Theme.textMuted; textFormat: Text.PlainText }
                    Text { text: modelData.value; color: modelData.alert ? Theme.warn : Theme.accent; font.pixelSize: 24 }
                    Row {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 34
                        spacing: 1
                        Repeater {
                            model: modelData.history
                            delegate: Rectangle {
                                required property real modelData
                                width: 2
                                height: Math.max(1, 34 * modelData)
                                y: 34 - height
                                color: Theme.accent
                            }
                        }
                    }
                    Text {
                        text: modelData.slot > 0 ? qsTr("%1 · bar slot %2").arg(modelData.source).arg(modelData.slot)
                                                 : modelData.source
                        color: Theme.textMuted
                        font.pixelSize: 11
                        textFormat: Text.PlainText
                    }
                }
            }
        }
    }
}
