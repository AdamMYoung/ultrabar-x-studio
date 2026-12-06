import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: Theme.spacing
        Text { text: "Scenes"; color: Theme.text; font.pixelSize: 30; font.weight: Font.DemiBold }
        Text { text: "Higher scenes win when several triggers match."; color: Theme.textMuted }

        RowLayout {
            TextField { id: newName; objectName: "newSceneName"; placeholderText: "Name"; Accessible.name: "New scene name" }
            Button { objectName: "captureButton"; text: "Capture current"; onClicked: { studio.captureScene(newName.text); newName.text = "" } }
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
                        Text { text: modelData.name; color: Theme.text; font.pixelSize: 16; Layout.fillWidth: true }
                        Text { text: modelData.triggers + (modelData.hold > 0 ? "  · hold " + modelData.hold + " min" : ""); color: Theme.textMuted }
                        Button { text: "Up"; onClicked: studio.moveScene(modelData.id, -1); Accessible.name: "Raise priority of " + modelData.name }
                        Button { text: "Down"; onClicked: studio.moveScene(modelData.id, 1); Accessible.name: "Lower priority of " + modelData.name }
                        Button { text: "Preview"; onClicked: studio.previewScene(modelData.id) }
                        Button { text: "Copy"; onClicked: studio.duplicateScene(modelData.id) }
                        Button { text: "Delete"; onClicked: studio.deleteScene(modelData.id) }
                    }
                    Flow {
                        Layout.fillWidth: true
                        spacing: 8
                        Repeater {
                            model: modelData.fields
                            delegate: Text {
                                required property var modelData
                                text: modelData.field + ": " + modelData.state
                                color: modelData.state === "Overridden" ? Theme.accent : Theme.textMuted
                            }
                        }
                    }
                }
            }
        }

        Text { text: "Trigger simulator"; color: Theme.text; font.pixelSize: 18 }
        RowLayout {
            ComboBox { id: kind; objectName: "simKind"; model: ["app", "presence", "time", "ha", "key"]; Accessible.name: "Trigger kind" }
            TextField { id: value; objectName: "simValue"; placeholderText: "value"; Accessible.name: "Trigger value" }
            Button { text: "Simulate"; onClicked: studio.simulate(kind.currentText, value.text) }
        }
        Text { objectName: "simResult"; text: studio.simulation; color: Theme.textMuted; wrapMode: Text.Wrap; Layout.fillWidth: true }
    }
}
