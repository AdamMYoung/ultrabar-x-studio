import QtQuick
import QtQuick.Templates as T
import ".."

T.TextField {
    id: control
    implicitWidth: 200
    implicitHeight: 36
    leftPadding: 12
    rightPadding: 12
    topPadding: 8
    bottomPadding: 8
    font.family: Theme.fontFamily
    font.pixelSize: Theme.textBody
    color: Theme.text
    selectionColor: Theme.accent
    selectedTextColor: Theme.accentInk
    verticalAlignment: TextInput.AlignVCenter
    opacity: enabled ? 1 : 0.45

    Text {
        x: control.leftPadding
        anchors.verticalCenter: parent.verticalCenter
        width: control.width - control.leftPadding - control.rightPadding
        visible: !control.length && !control.preeditText
        text: control.placeholderText
        font: control.font
        color: Theme.textMuted
        elide: Text.ElideRight
        textFormat: Text.PlainText
    }
    background: Rectangle {
        radius: Theme.radius
        color: control.readOnly ? Theme.surface : Theme.field
        border.width: control.activeFocus ? 2 : 1
        border.color: control.activeFocus ? Theme.accent : Theme.border
    }
}
