import QtQuick
import QtQuick.Templates as T
import ".."

// Chip button. `highlighted` is the primary action; `flat` is the quiet variant.
T.Button {
    id: control
    implicitWidth: Math.max(implicitBackgroundWidth, implicitContentWidth + leftPadding + rightPadding)
    implicitHeight: Math.max(implicitBackgroundHeight, implicitContentHeight + topPadding + bottomPadding)
    leftPadding: 14
    rightPadding: 14
    topPadding: 8
    bottomPadding: 8
    opacity: enabled ? 1 : 0.45
    hoverEnabled: true
    font.family: Theme.fontFamily
    font.pixelSize: 13

    contentItem: Text {
        text: control.text
        font.family: control.font.family
        font.pixelSize: control.font.pixelSize
        font.variableAxes: ({ "wght": control.highlighted ? 600 : 500 })
        color: control.highlighted ? Theme.accentInk : Theme.text
        textFormat: Text.PlainText
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    background: Rectangle {
        implicitHeight: 34
        radius: Theme.radius
        color: control.highlighted ? (control.hovered ? Qt.lighter(Theme.accent, 1.08) : Theme.accent)
               : control.down || control.checked ? Theme.surfaceRaised
               : control.hovered ? Theme.hover
               : control.flat ? "transparent" : Theme.raised
        border.width: control.visualFocus ? 2 : control.flat || control.highlighted ? 0 : 1
        border.color: control.visualFocus ? Theme.accent : control.hovered ? Theme.borderHover : Theme.border
        scale: control.down ? 0.97 : 1
        Behavior on color { ColorAnimation { duration: Theme.animationMs } }
        Behavior on scale { NumberAnimation { duration: Theme.animationMs / 3 } }
    }
}
