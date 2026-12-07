import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: Theme.spacing
        Text { text: qsTr("Scenes"); color: Theme.text; font.pixelSize: 30; font.weight: Font.DemiBold }
        Text { text: qsTr("Higher scenes win when several triggers match."); color: Theme.textMuted }

        RowLayout {
            TextField { id: newName; objectName: "newSceneName"; placeholderText: qsTr("Name"); Accessible.name: qsTr("New scene name") }
            Button { objectName: "captureButton"; text: qsTr("Capture current"); onClicked: { studio.captureScene(newName.text); newName.text = "" } }
        }

        ListView {
            objectName: "sceneList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            model: studio.sceneDetails
            spacing: 8
            clip: true
            delegate: Rectangle {
                required property var modelData
                width: ListView.view.width
                height: 96
                radius: Theme.radius
                color: Theme.surface
                border.color: Theme.border
                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 12
                    RowLayout {
                        Text {
                            text: studio.attentionScenes.indexOf(modelData.name) >= 0
                                  ? qsTr("%1 (reconnect needed)").arg(modelData.name) : modelData.name
                            color: Theme.text
                            font.pixelSize: 16
                            Layout.fillWidth: true
                        }
                        Text { text: (modelData.triggers || qsTr("manual only")) + (modelData.hold > 0 ? qsTr("  · hold %1 min").arg(modelData.hold) : ""); color: Theme.textMuted }
                        Button { text: qsTr("Up"); onClicked: studio.moveScene(modelData.id, -1); Accessible.name: qsTr("Raise priority of %1").arg(modelData.name) }
                        Button { text: qsTr("Down"); onClicked: studio.moveScene(modelData.id, 1); Accessible.name: qsTr("Lower priority of %1").arg(modelData.name) }
                        Button { text: qsTr("Preview"); onClicked: studio.previewScene(modelData.id) }
                        Button { text: qsTr("Copy"); onClicked: studio.duplicateScene(modelData.id) }
                        Button { text: qsTr("Delete"); onClicked: studio.deleteScene(modelData.id) }
                    }
                    Flow {
                        Layout.fillWidth: true
                        spacing: 8
                        Repeater {
                            model: modelData.fields
                            delegate: Text {
                                required property var modelData
                                text: (modelData.overridden ? qsTr("%1: Overridden") : qsTr("%1: Inherited")).arg(modelData.field)
                                color: modelData.overridden ? Theme.accent : Theme.textMuted
                            }
                        }
                    }
                }
            }
        }

        Text { text: qsTr("Trigger simulator"); color: Theme.text; font.pixelSize: 18 }
        RowLayout {
            ComboBox { id: kind; objectName: "simKind"; model: ["app", "presence", "time", "ha", "key"]; Accessible.name: qsTr("Trigger kind") }
            TextField { id: value; objectName: "simValue"; placeholderText: qsTr("value"); Accessible.name: qsTr("Trigger value") }
            Button { text: qsTr("Simulate"); onClicked: studio.simulate(kind.currentText, value.text) }
        }
        Text { objectName: "simResult"; text: studio.simulation; color: Theme.textMuted; wrapMode: Text.Wrap; Layout.fillWidth: true }
    }
}
