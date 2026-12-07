import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: Theme.spacing
        Text { text: qsTr("Plugins"); color: Theme.text; font.pixelSize: 30; font.weight: Font.DemiBold }
        ListView {
            objectName: "pluginList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            model: studio.plugins
            spacing: 8
            clip: true
            delegate: Rectangle {
                required property var modelData
                width: ListView.view.width
                height: 60
                radius: Theme.radius
                color: Theme.surface
                border.color: Theme.border
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 14
                    Text { text: qsTr("%1  v%2").arg(modelData.name).arg(modelData.version); color: Theme.text; Layout.fillWidth: true }
                    Text {
                        text: modelData.running ? qsTr("Running") : modelData.detail
                        color: modelData.running ? Theme.ok : Theme.warn
                    }
                }
            }
        }
    }
}
