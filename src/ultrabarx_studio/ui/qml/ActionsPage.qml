import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: Theme.spacing
        Text { text: qsTr("Actions"); color: Theme.text; font.pixelSize: 30; font.weight: Font.DemiBold }
        ComboBox {
            id: picker
            objectName: "actionPicker"
            Layout.fillWidth: true
            model: studio.actions
            textRole: "title"
            Accessible.name: qsTr("Action")
        }
        Text {
            objectName: "paramHint"
            color: Theme.textMuted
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
        Button {
            objectName: "runButton"
            text: qsTr("Run")
            enabled: studio.actions.length > 0
            onClicked: studio.runAction(studio.actions[picker.currentIndex].id, params.text)
        }
        Text { objectName: "actionResult"; text: studio.actionResult; color: Theme.textMuted }
        Item { Layout.fillHeight: true }
    }
}
