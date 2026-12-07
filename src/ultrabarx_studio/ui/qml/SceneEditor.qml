import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: editor
    objectName: "sceneEditorPopup"
    modal: true
    focus: true
    width: 640
    height: Math.min(640, Overlay.overlay ? Overlay.overlay.height - 40 : 640)
    anchors.centerIn: Overlay.overlay
    padding: 16
    background: Rectangle { radius: Theme.radius; color: Theme.surfaceRaised; border.color: Theme.border }
    readonly property var scene: sceneEditor.scene

    ScrollView {
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth

        ColumnLayout {
            width: parent.width
            spacing: 8

            RowLayout {
                TextField {
                    objectName: "sceneName"
                    Layout.fillWidth: true
                    text: editor.scene.name || ""
                    Accessible.name: qsTr("Scene name")
                    onEditingFinished: if (text !== editor.scene.name) sceneEditor.rename(text)
                }
                Text { text: qsTr("Hold (minutes)"); color: Theme.textMuted }
                SpinBox {
                    from: 0
                    to: 240
                    value: editor.scene.hold || 0
                    Accessible.name: qsTr("Hold minutes")
                    onValueModified: sceneEditor.setHold(value)
                }
            }
            Text { objectName: "editorError"; text: sceneEditor.error; color: Theme.warn; textFormat: Text.PlainText; wrapMode: Text.Wrap; Layout.fillWidth: true }

            Text { text: qsTr("Settings"); color: Theme.text; font.pixelSize: 16 }
            Repeater {
                model: editor.scene.fields || []
                delegate: RowLayout {
                    required property var modelData
                    Layout.fillWidth: true
                    Text { text: modelData.field; color: modelData.overridden ? Theme.accent : Theme.textMuted; Layout.preferredWidth: 110 }
                    TextField {
                        Layout.fillWidth: true
                        text: modelData.value
                        readOnly: !modelData.overridden || !modelData.editable
                        Accessible.name: modelData.field
                        onEditingFinished: if (!readOnly && text !== modelData.value) sceneEditor.setValue(modelData.field, text)
                    }
                    Button {
                        text: modelData.overridden ? qsTr("Reset") : qsTr("Override")
                        onClicked: modelData.overridden ? sceneEditor.reset(modelData.field) : sceneEditor.override(modelData.field)
                    }
                }
            }

            Text { text: qsTr("Triggers"); color: Theme.text; font.pixelSize: 16 }
            Repeater {
                model: editor.scene.triggers || []
                delegate: RowLayout {
                    required property var modelData
                    required property int index
                    CheckBox {
                        text: qsTr("%1: %2").arg(modelData.kind).arg(modelData.value)
                        checked: modelData.enabled
                        onToggled: sceneEditor.setTriggerEnabled(index, checked)
                    }
                    Button { text: qsTr("Remove"); onClicked: sceneEditor.removeTrigger(index) }
                }
            }
            RowLayout {
                ComboBox { id: kind; model: sceneEditor.triggerKinds; Accessible.name: qsTr("Trigger kind") }
                TextField { id: triggerValue; placeholderText: qsTr("value"); Accessible.name: qsTr("Trigger value") }
                Button { text: qsTr("Add trigger"); onClicked: sceneEditor.addTrigger(kind.currentText, triggerValue.text) }
            }

            Text { text: qsTr("Run when the scene starts"); color: Theme.text; font.pixelSize: 16 }
            Repeater {
                model: editor.scene.enter || []
                delegate: RowLayout {
                    required property string modelData
                    required property int index
                    Text { text: modelData; color: Theme.textMuted; textFormat: Text.PlainText; Layout.fillWidth: true }
                    Button { text: qsTr("Remove"); onClicked: sceneEditor.removeEnterAction(index) }
                }
            }
            RowLayout {
                ComboBox { id: action; model: studio.actions; textRole: "title"; Layout.preferredWidth: 260; Accessible.name: qsTr("Action") }
                TextField { id: actionParams; placeholderText: qsTr("key=value"); Accessible.name: qsTr("Parameters") }
                Button {
                    text: qsTr("Add")
                    enabled: action.currentIndex >= 0
                    onClicked: sceneEditor.addEnterAction(studio.actions[action.currentIndex].id, actionParams.text)
                }
            }
            Button { text: qsTr("Close"); onClicked: editor.close() }
        }
    }
}
