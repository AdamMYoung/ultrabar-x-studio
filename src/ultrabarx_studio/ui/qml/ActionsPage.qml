import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Run any action once, without binding it.
Item {
    UCard {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 28
        anchors.topMargin: 18
        height: column.implicitHeight + 36

        ColumnLayout {
            id: column
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 18
            spacing: 12

            SectionLabel { text: qsTr("Run an action once") }
            UText { visible: studio.actions.length === 0; role: "muted"; text: qsTr("No actions yet. Enable a plugin in the Library.") }
            ComboBox {
                id: picker
                objectName: "actionPicker"
                Layout.fillWidth: true
                model: studio.actions
                textRole: "title"
                Accessible.name: qsTr("Action")
            }
            UText {
                objectName: "paramHint"
                role: "muted"
                text: picker.currentIndex >= 0 && studio.actions.length > 0
                      ? (studio.actions[picker.currentIndex].params
                         ? qsTr("Parameters: %1").arg(studio.actions[picker.currentIndex].params) : qsTr("No parameters"))
                      : ""
            }
            TextField {
                id: params
                objectName: "paramsField"
                Layout.fillWidth: true
                placeholderText: qsTr("key=value key2=value2")
                Accessible.name: qsTr("Parameters")
            }
            RowLayout {
                spacing: 12
                Button {
                    objectName: "runButton"
                    highlighted: true
                    text: qsTr("Run")
                    enabled: studio.actions.length > 0
                    onClicked: studio.runAction(studio.actions[picker.currentIndex].id, params.text)
                }
                UText {
                    objectName: "actionResult"
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    color: studio.actionFailed ? Theme.danger : Theme.ok
                    text: studio.actionResult
                }
            }
        }
    }
}
