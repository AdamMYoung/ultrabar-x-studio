import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: Theme.spacing
        Text { text: qsTr("Metrics"); color: Theme.text; font.pixelSize: 30; font.weight: Font.DemiBold }
        ListView {
            objectName: "metricList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            model: studio.metrics
            spacing: 8
            clip: true
            delegate: Rectangle {
                required property var modelData
                width: ListView.view.width
                height: 52
                radius: Theme.radius
                color: Theme.surface
                border.color: Theme.border
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 14
                    Text { text: modelData.key; color: Theme.textMuted; Layout.fillWidth: true }
                    Text { text: modelData.value; color: Theme.accent; font.pixelSize: 20 }
                }
            }
        }
    }
}
