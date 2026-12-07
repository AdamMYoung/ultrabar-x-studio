import QtQuick
import QtQuick.Templates as T
import ".."

T.CheckBox {
    id: control
    implicitWidth: implicitContentWidth + leftPadding + rightPadding
    implicitHeight: 28
    spacing: 8
    hoverEnabled: true
    font.family: Theme.fontFamily
    font.pixelSize: 13

    indicator: Rectangle {
        implicitWidth: 18
        implicitHeight: 18
        x: control.leftPadding
        anchors.verticalCenter: parent.verticalCenter
        radius: 5
        color: control.checked ? Theme.accent : Theme.field
        border.width: control.visualFocus ? 2 : 1
        border.color: control.visualFocus ? Theme.text : control.checked ? Theme.accent : Theme.borderHover
        Behavior on color { ColorAnimation { duration: Theme.animationMs } }
        Text {
            anchors.centerIn: parent
            visible: control.checked
            text: "✓"
            color: Theme.accentInk
            font.pixelSize: 13
        }
    }
    contentItem: Text {
        leftPadding: control.indicator.width + control.spacing
        text: control.text
        font: control.font
        color: Theme.text
        textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter
    }
}
