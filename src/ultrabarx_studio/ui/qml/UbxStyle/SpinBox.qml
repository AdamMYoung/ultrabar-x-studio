import QtQuick
import QtQuick.Templates as T
import ".."

T.SpinBox {
    id: control
    implicitWidth: 120
    implicitHeight: 36
    leftPadding: 34
    rightPadding: 34
    font.family: Theme.monoFamily
    font.pixelSize: 13
    validator: IntValidator { bottom: Math.min(control.from, control.to); top: Math.max(control.from, control.to) }

    contentItem: TextInput {
        text: control.displayText
        font: control.font
        color: Theme.text
        horizontalAlignment: Qt.AlignHCenter
        verticalAlignment: Qt.AlignVCenter
        readOnly: !control.editable
        validator: control.validator
        inputMethodHints: Qt.ImhDigitsOnly
    }
    up.indicator: Text {
        x: control.width - width
        width: 32
        height: control.height
        text: "+"
        color: enabled ? Theme.text : Theme.textMuted
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
    }
    down.indicator: Text {
        width: 32
        height: control.height
        text: "−"
        color: enabled ? Theme.text : Theme.textMuted
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
    }
    background: Rectangle {
        radius: Theme.radius
        color: Theme.field
        border.width: control.activeFocus ? 2 : 1
        border.color: control.activeFocus ? Theme.accent : Theme.border
    }
}
