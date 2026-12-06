import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: Theme.spacing
        Text { text: "Actions"; color: Theme.text; font.pixelSize: 30; font.weight: Font.DemiBold }
        ComboBox {
            id: picker
            objectName: "actionPicker"
            Layout.fillWidth: true
            model: studio.actions
            textRole: "title"
            Accessible.name: "Action"
        }
        Text {
            objectName: "paramHint"
            color: Theme.textMuted
            text: picker.currentIndex >= 0 && studio.actions.length > 0
                  ? (studio.actions[picker.currentIndex].params
                     ? "Parameters: " + studio.actions[picker.currentIndex].params : "No parameters")
                  : ""
        }
        TextField {
            id: params
            objectName: "paramsField"
            Layout.fillWidth: true
            placeholderText: "key=value key2=value2"
            Accessible.name: "Parameters"
        }
        Button {
            objectName: "runButton"
            text: "Run"
            enabled: studio.actions.length > 0
            onClicked: studio.runAction(studio.actions[picker.currentIndex].id, params.text)
        }
        Text { objectName: "actionResult"; text: studio.actionResult; color: Theme.textMuted }
        Item { Layout.fillHeight: true }
    }
}
