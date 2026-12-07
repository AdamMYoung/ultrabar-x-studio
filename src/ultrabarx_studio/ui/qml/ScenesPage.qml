import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    signal navigate(string key)
    readonly property string selected: sceneEditor.scene.id || ""
    property bool creating: false

    function create(id) {
        sceneEditor.select(id)
        newName.text = ""
        creating = false
    }

    RowLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: 22

        // The list: the Base, then scenes in priority order.
        ColumnLayout {
            Layout.preferredWidth: page.width < 960 ? 290 : 340
            Layout.maximumWidth: Layout.preferredWidth
            Layout.fillHeight: true
            spacing: 12

            RowLayout {
                UText { role: "title"; text: qsTr("Scenes"); Layout.fillWidth: true }
                Button {
                    objectName: "newSceneButton"
                    highlighted: true
                    text: page.creating ? qsTr("Cancel") : qsTr("New scene")
                    onClicked: page.creating = !page.creating
                }
            }

            UCard {
                Layout.fillWidth: true
                visible: Layout.preferredHeight > 0
                clip: true
                Layout.preferredHeight: page.creating ? createColumn.implicitHeight + 24 : 0
                Behavior on Layout.preferredHeight { NumberAnimation { duration: Theme.animationMs; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easing } }
                ColumnLayout {
                    id: createColumn
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.margins: 12
                    spacing: 8
                    TextField { id: newName; objectName: "newSceneName"; Layout.fillWidth: true; placeholderText: qsTr("Name"); Accessible.name: qsTr("New scene name") }
                    Button {
                        objectName: "captureButton"
                        Layout.fillWidth: true
                        text: qsTr("Capture the current setup")
                        onClicked: page.create(studio.captureScene(newName.text))
                    }
                    RowLayout {
                        ComboBox { id: template; objectName: "templateBox"; Layout.fillWidth: true; model: sceneEditor.templates; Accessible.name: qsTr("Template") }
                        Button {
                            text: qsTr("Use template")
                            onClicked: { sceneEditor.create(template.currentText, newName.text); newName.text = ""; page.creating = false }
                        }
                    }
                }
            }

            UText {
                Layout.fillWidth: true
                role: "muted"
                wrapMode: Text.Wrap
                font.pixelSize: 13
                text: qsTr("A scene stores only what it changes. When several triggers match, the scene higher in this list wins.")
            }

            SceneCard {
                objectName: "baseCard"
                Layout.fillWidth: true
                sceneId: ""
                name: qsTr("Base")
                subtitle: qsTr("What every scene starts from")
                active: studio.scenes.length > 0 && studio.scenes[0].active
                selected: page.selected === ""
                onClicked: sceneEditor.select("")
            }

            ListView {
                objectName: "sceneList"
                Layout.fillWidth: true
                Layout.fillHeight: true
                model: studio.sceneDetails
                spacing: 8
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                delegate: RowLayout {
                    id: entry
                    required property var modelData
                    required property int index
                    width: ListView.view.width
                    spacing: 6
                    SceneCard {
                        Layout.fillWidth: true
                        sceneId: entry.modelData.id
                        name: entry.modelData.name
                        chips: entry.modelData.triggers ? entry.modelData.triggers.split(", ") : []
                        readonly property int changes: entry.modelData.fields.filter(f => f.overridden).length
                        subtitle: studio.attentionScenes.indexOf(entry.modelData.name) >= 0 ? qsTr("Reconnect needed")
                                  : (entry.modelData.triggers ? qsTr("%1 changed from Base").arg(changes)
                                     : qsTr("Manual only · %1 changed from Base").arg(changes))
                        warning: studio.attentionScenes.indexOf(entry.modelData.name) >= 0
                        active: studio.scenes.some(s => s.id === entry.modelData.id && s.active)
                        selected: page.selected === entry.modelData.id
                        onClicked: sceneEditor.select(entry.modelData.id)
                    }
                    ColumnLayout {
                        spacing: 6
                        Button { text: "↑"; enabled: entry.index > 0; Accessible.name: qsTr("Raise priority of %1").arg(entry.modelData.name); onClicked: studio.moveScene(entry.modelData.id, -1) }
                        Button { text: "↓"; enabled: entry.index < entry.ListView.view.count - 1; Accessible.name: qsTr("Lower priority of %1").arg(entry.modelData.name); onClicked: studio.moveScene(entry.modelData.id, 1) }
                    }
                }
            }
        }

        // The selected setup.
        ScrollView {
            id: detail
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth

            ColumnLayout {
                width: detail.availableWidth
                spacing: Theme.spacing

                UCard {
                    Layout.fillWidth: true
                    Layout.preferredHeight: headerColumn.implicitHeight + 36
                    ColumnLayout {
                        id: headerColumn
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.margins: 18
                        spacing: 12
                        SectionLabel { text: page.selected ? qsTr("Scene") : qsTr("Starting point") }
                        UText { visible: !page.selected; role: "title"; text: qsTr("Base") }
                        TextField {
                            objectName: "sceneName"
                            visible: page.selected !== ""
                            Layout.fillWidth: true
                            font.pixelSize: 18
                            text: sceneEditor.scene.name || ""
                            Accessible.name: qsTr("Scene name")
                            onEditingFinished: if (page.selected && text !== sceneEditor.scene.name) sceneEditor.rename(text)
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 8
                            Button {
                                objectName: "activateScene"
                                text: enabled ? qsTr("Activate") : qsTr("Active now")
                                enabled: !studio.scenes.some(s => s.id === page.selected && s.active)
                                onClicked: studio.activateScene(page.selected)
                            }
                            Button { visible: page.selected !== ""; text: qsTr("Preview"); onClicked: studio.previewScene(page.selected) }
                            Button { visible: page.selected !== ""; text: qsTr("Duplicate"); onClicked: sceneEditor.select(studio.duplicateScene(page.selected)) }
                            Button {
                                objectName: "deleteScene"
                                visible: page.selected !== ""
                                text: qsTr("Delete")
                                Accessible.description: qsTr("Undo is in the header")
                                onClicked: { studio.deleteScene(page.selected); sceneEditor.select("") }
                            }
                            Button {
                                objectName: "editOnBar"
                                highlighted: true
                                text: qsTr("Edit on the bar")
                                onClicked: { studio.activateScene(page.selected); page.navigate("bar") }
                            }
                        }
                        UText {
                            Layout.fillWidth: true
                            role: "muted"
                            wrapMode: Text.Wrap
                            text: page.selected
                                  ? qsTr("Settings you override here replace the Base while this scene is active.")
                                  : qsTr("Edit the Base on the Bar page. Scenes follow it unless they override a setting.")
                        }
                    }
                }

                SceneEditor {
                    Layout.fillWidth: true
                    visible: page.selected !== ""
                }

                UCard {
                    Layout.fillWidth: true
                    Layout.preferredHeight: simulator.implicitHeight + 36
                    ColumnLayout {
                        id: simulator
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.margins: 18
                        spacing: 10
                        SectionLabel { text: qsTr("Trigger simulator") }
                        RowLayout {
                            ComboBox { id: kind; objectName: "simKind"; model: sceneEditor.triggerKinds; Accessible.name: qsTr("Trigger kind") }
                            TextField { id: value; objectName: "simValue"; Layout.fillWidth: true; placeholderText: qsTr("value"); Accessible.name: qsTr("Trigger value") }
                            Button { text: qsTr("Simulate"); onClicked: studio.simulate(kind.currentText, value.text) }
                        }
                        UText { objectName: "simResult"; Layout.fillWidth: true; role: "muted"; wrapMode: Text.Wrap; visible: text !== ""; text: studio.simulation }
                    }
                }
            }
        }
    }
}
