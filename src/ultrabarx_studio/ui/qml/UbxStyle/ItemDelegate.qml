import QtQuick
import QtQuick.Templates as T
import ".."

// A selectable list row.
T.ItemDelegate {
    id: control
    implicitWidth: implicitContentWidth + leftPadding + rightPadding
    implicitHeight: Math.max(38, implicitContentHeight + topPadding + bottomPadding)
    leftPadding: 12
    rightPadding: 12
    hoverEnabled: true
    font.family: Theme.fontFamily
    font.pixelSize: 13

    contentItem: Text {
        text: control.text
        font: control.font
        color: Theme.text
        textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    background: Rectangle {
        radius: Theme.radius
        color: control.highlighted ? Theme.surfaceRaised : control.hovered ? Theme.hover : "transparent"
        border.width: control.visualFocus ? 2 : 0
        border.color: Theme.accent
        Behavior on color { ColorAnimation { duration: Theme.animationMs } }
    }
}
