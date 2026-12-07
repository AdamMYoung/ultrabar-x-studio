import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Settings, triggers and enter actions of the selected scene.
ColumnLayout {
    id: editor
    objectName: "sceneEditorPanel"
    readonly property var scene: sceneEditor.scene
    spacing: Theme.spacing

    readonly property var fieldNames: ({
        "slots": qsTr("Core slots"),
        "face": qsTr("VivoCube face"),
        "keys": qsTr("Keys"),
        "knob_target": qsTr("Dial turns")
    })

    component Panel: UCard {
        default property alias rows: column.data
        property string title: ""
        Layout.fillWidth: true
        Layout.preferredHeight: column.implicitHeight + 36
        ColumnLayout {
            id: column
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 18
            spacing: 8
            SectionLabel { text: parent.parent.title }
        }
    }

    UText {
        objectName: "editorError"
        Layout.fillWidth: true
        visible: text !== ""
        wrapMode: Text.Wrap
        color: Theme.warn
        text: sceneEditor.error
    }

    Panel {
        title: qsTr("Settings")
        Repeater {
            model: editor.scene.fields || []
            delegate: ColumnLayout {
                id: setting
                required property var modelData
                Layout.fillWidth: true
                spacing: 2
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    UText {
                        text: editor.fieldNames[modelData.field] || modelData.field
                        color: modelData.overridden ? Theme.accent : Theme.textMuted
                        Layout.preferredWidth: 110
                    }
                    TextField {
                        Layout.fillWidth: true
                        text: modelData.value
                        readOnly: !modelData.overridden || !modelData.editable
                        Accessible.name: editor.fieldNames[modelData.field] || modelData.field
                        onEditingFinished: if (!readOnly && text !== modelData.value) sceneEditor.setValue(modelData.field, text)
                    }
                    Button {
                        Layout.preferredWidth: 96
                        text: modelData.overridden ? qsTr("Reset") : qsTr("Override")
                        onClicked: modelData.overridden ? sceneEditor.reset(modelData.field) : sceneEditor.override(modelData.field)
                    }
                }
                UText {
                    visible: (setting.modelData.hint || "") !== ""
                    Layout.fillWidth: true
                    Layout.leftMargin: 120
                    role: "muted"
                    font.pixelSize: Theme.textSmall
                    wrapMode: Text.Wrap
                    text: setting.modelData.hint || ""
                }
            }
        }
        UText {
            Layout.fillWidth: true
            role: "muted"
            font.pixelSize: Theme.textSmall
            wrapMode: Text.Wrap
            text: qsTr("Key presses take effect now. The face and dial setting are saved but not applied yet.")
        }
    }

    Panel {
        title: qsTr("Triggers")
        Repeater {
            model: editor.scene.triggers || []
            delegate: RowLayout {
                required property var modelData
                required property int index
                CheckBox {
                    Layout.fillWidth: true
                    text: qsTr("%1: %2").arg(modelData.kind).arg(modelData.value)
                    checked: modelData.enabled
                    onToggled: sceneEditor.setTriggerEnabled(index, checked)
                }
                Button { text: qsTr("Remove"); onClicked: sceneEditor.removeTrigger(index) }
            }
        }
        RowLayout {
            ComboBox { id: kind; Layout.preferredWidth: 130; model: sceneEditor.triggerKinds; Accessible.name: qsTr("Trigger kind") }
            TextField { id: triggerValue; Layout.fillWidth: true; placeholderText: qsTr("value"); Accessible.name: qsTr("Trigger value") }
            Button { text: qsTr("Add trigger"); onClicked: sceneEditor.addTrigger(kind.currentText, triggerValue.text) }
        }
        RowLayout {
            UText { role: "muted"; text: qsTr("Hold (minutes)") }
            SpinBox {
                from: 0
                to: 240
                value: editor.scene.hold || 0
                Accessible.name: qsTr("Hold minutes")
                onValueModified: sceneEditor.setHold(value)
            }
        }
    }

    Panel {
        title: qsTr("Run when the scene starts")
        Repeater {
            model: editor.scene.enter || []
            delegate: RowLayout {
                required property string modelData
                required property int index
                UText { role: "mono"; text: modelData; elide: Text.ElideRight; Layout.fillWidth: true }
                Button { text: qsTr("Remove"); onClicked: sceneEditor.removeEnterAction(index) }
            }
        }
        ComboBox {
            id: action
            objectName: "enterAction"
            Layout.fillWidth: true
            model: studio.actions
            textRole: "title"
            Accessible.name: qsTr("Action")
        }
        ParamForm {
            id: actionParams
            objectName: "enterParams"
            Layout.fillWidth: true
            actionId: action.currentIndex >= 0 && action.currentIndex < studio.actions.length
                      ? studio.actions[action.currentIndex].id : ""
        }
        Button {
            text: qsTr("Add")
            enabled: action.currentIndex >= 0
            onClicked: sceneEditor.addEnterAction(studio.actions[action.currentIndex].id, actionParams.text())
        }
    }
}
