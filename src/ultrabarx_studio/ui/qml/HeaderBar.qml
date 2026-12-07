import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Scene switcher, search, alerts, undo and the device pill.
Item {
    id: header
    signal search()
    signal navigate(string key)
    implicitHeight: 62

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 24
        anchors.rightMargin: 24
        spacing: 14

        UCard {
            radius: 12
            Layout.preferredHeight: 38
            Layout.preferredWidth: sceneLabel.implicitWidth + sceneList.width + 30
            RowLayout {
                anchors.fill: parent
                anchors.margins: 4
                spacing: 8
                SectionLabel { id: sceneLabel; text: qsTr("Scene"); Layout.leftMargin: 8 }
                ListView {
                    id: sceneList
                    objectName: "sceneSwitcher"
                    Layout.preferredWidth: Math.min(contentWidth, 360)
                    Layout.fillHeight: true
                    orientation: ListView.Horizontal
                    boundsBehavior: Flickable.StopAtBounds
                    spacing: 2
                    clip: true
                    model: studio.scenes
                    delegate: Button {
                        required property var modelData
                        height: ListView.view.height
                        flat: true
                        checked: modelData.active
                        text: modelData.name
                        Accessible.name: qsTr("Switch to %1").arg(modelData.name)
                        onClicked: studio.activateScene(modelData.id)
                    }
                }
            }
        }

        Button {
            objectName: "searchButton"
            Layout.fillWidth: true
            Layout.maximumWidth: 320
            Layout.minimumWidth: 120
            text: qsTr("Search or jump to…")
            Accessible.name: qsTr("Search or jump to")
            onClicked: header.search()
        }
        Item { Layout.fillWidth: true }

        Repeater {
            objectName: "alerts"
            model: studio.alerts
            delegate: Button {
                required property var modelData
                text: modelData.label
                onClicked: header.navigate(modelData.page)
                background: Rectangle { radius: Theme.radius; color: Theme.warnSurface; border.color: Theme.warnBorder }
            }
        }

        Button {
            objectName: "undoButton"
            text: studio.undoDepth > 0 ? qsTr("Undo  %1").arg(studio.undoDepth) : qsTr("Undo")
            enabled: studio.undoDepth > 0
            Accessible.name: qsTr("Undo the last scene change")
            onClicked: studio.undoScene()
        }

        Button {
            objectName: "devicePill"
            leftPadding: 30
            text: studio.reconnecting ? qsTr("Reconnecting…")
                  : studio.connected ? studio.deviceName : qsTr("No device")
            Accessible.name: studio.status
            onClicked: header.navigate("device")
            background: Rectangle {
                radius: height / 2
                color: parent.hovered ? Theme.hover : Theme.raised
                border.width: parent.visualFocus ? 2 : 1
                border.color: parent.visualFocus ? Theme.accent : Theme.border
                StatusDot {
                    x: 14
                    anchors.verticalCenter: parent.verticalCenter
                    tone: studio.reconnecting ? Theme.warn : studio.connected ? Theme.ok : Theme.textMuted
                    pulsing: studio.connected && !studio.reconnecting
                }
            }
        }
    }
}
