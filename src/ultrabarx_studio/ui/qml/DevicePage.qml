import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: Theme.spacing

        Text { text: qsTr("Device"); color: Theme.text; font.pixelSize: 30; font.weight: Font.DemiBold }
        Text {
            objectName: "statusText"
            text: studio.status
            color: studio.connected ? Theme.ok : Theme.textMuted
            font.pixelSize: 15
        }
        RowLayout {
            spacing: 10
            Button {
                objectName: "connectButton"
                text: qsTr("Connect")
                enabled: !studio.connected
                onClicked: studio.connectDevice()
            }
            Button {
                objectName: "disconnectButton"
                text: qsTr("Disconnect")
                enabled: studio.connected
                onClicked: studio.disconnectDevice()
            }
        }
        ListView {
            objectName: "moduleList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            model: studio.modules
            spacing: 8
            clip: true
            delegate: Rectangle {
                required property var modelData
                width: ListView.view.width
                height: 56
                radius: Theme.radius
                color: Theme.surface
                border.color: Theme.border
                Accessible.name: (modelData.online ? qsTr("%1, online") : qsTr("%1, offline")).arg(modelData.name)
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 14
                    Text { text: modelData.name; color: Theme.text; font.pixelSize: 16; Layout.fillWidth: true }
                    Text { text: modelData.serial; color: Theme.textMuted; font.family: "monospace" }
                    Rectangle {
                        width: 10; height: 10; radius: 5
                        color: modelData.online ? Theme.ok : Theme.warn
                    }
                }
            }
        }
    }
}
