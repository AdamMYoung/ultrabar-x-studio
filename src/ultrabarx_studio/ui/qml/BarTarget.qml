import QtQuick
import QtQuick.Controls

// A selectable spot on the bar: a screen slot, a key or the knob.
Button {
    id: target
    property bool selected: false
    property bool round: false
    property string caption: ""
    property string detail: ""
    Accessible.name: detail ? qsTr("%1: %2").arg(caption).arg(detail) : caption

    contentItem: Column {
        spacing: 2
        topPadding: Math.max(0, (target.availableHeight - implicitHeight) / 2)
        Text {
            width: parent.width
            visible: text !== ""
            text: target.detail
            textFormat: Text.PlainText
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            maximumLineCount: 2
            elide: Text.ElideRight
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: 14
            font.variableAxes: ({ "wght": 600 })
        }
        Text {
            width: parent.width
            text: target.caption
            textFormat: Text.PlainText
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
            color: Theme.textMuted
            font.family: Theme.monoFamily
            font.pixelSize: 10
        }
    }
    leftPadding: 4
    rightPadding: 4
    topPadding: 4
    bottomPadding: 4
    background: Rectangle {
        radius: target.round ? width / 2 : 8
        color: target.hovered ? Theme.hover : Theme.raised
        border.width: target.selected || target.visualFocus ? 2 : 1
        border.color: target.selected || target.visualFocus ? Theme.accent : Theme.border
        Behavior on border.color { ColorAnimation { duration: Theme.animationMs } }
    }
}
