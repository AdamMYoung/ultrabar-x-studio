import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: Theme.spacing
        UText { role: "title"; text: qsTr("Monitor") }
        RowLayout {
            spacing: 10
            UText { role: "muted"; text: qsTr("Highlight CPU at or above") }
            SpinBox {
                objectName: "cpuThreshold"
                from: 1
                to: 100
                value: studio.cpuThreshold
                editable: true
                onValueModified: studio.setCpuThreshold(value)
                Accessible.name: qsTr("CPU alert percentage")
            }
            UText { role: "muted"; text: "%" }
        }
        RowLayout {
            visible: studio.metrics.length === 0
            spacing: 10
            StatusDot { pulsing: true; tone: Theme.accent }
            UText { role: "muted"; text: qsTr("Waiting for the first reading…") }
        }
        GridView {
            objectName: "metricList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            model: studio.metrics
            cellWidth: 232
            cellHeight: 150
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            delegate: UCard {
                required property var modelData
                width: 220
                height: 138
                border.width: modelData.alert ? 2 : 1
                border.color: modelData.alert ? Theme.warnBorder : Theme.cardBorder
                color: modelData.alert ? Theme.warnSurface : Theme.surface
                Behavior on color { ColorAnimation { duration: Theme.animationMs } }
                Accessible.name: modelData.alert
                                 ? qsTr("%1 %2, above threshold").arg(modelData.name).arg(modelData.value)
                                 : qsTr("%1 %2").arg(modelData.name).arg(modelData.value)
                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 14
                    spacing: 4
                    SectionLabel { text: modelData.name }
                    UText {
                        Layout.fillWidth: true
                        role: "title"
                        font.pixelSize: modelData.words ? 15 : 24
                        wrapMode: Text.Wrap
                        maximumLineCount: modelData.words ? 2 : 1
                        elide: Text.ElideRight
                        textFormat: Text.PlainText  // track titles come from elsewhere
                        color: modelData.alert ? Theme.warn : Theme.text
                        text: modelData.value
                    }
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
                    UText {
                        Layout.fillWidth: true
                        role: "muted"
                        font.pixelSize: 11
                        elide: Text.ElideRight
                        text: modelData.slot > 0 ? qsTr("%1 · bar slot %2").arg(modelData.source).arg(modelData.slot)
                                                 : modelData.source
                    }
                }
            }
        }
    }
}
