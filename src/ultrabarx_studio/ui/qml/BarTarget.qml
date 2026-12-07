import QtQuick
import QtQuick.Controls

// A selectable spot on the bar: a screen slot, a key or the knob.
Button {
    id: target
    property bool selected: false
    property bool round: false
    property bool textAtBottom: false  // when something sits on top of the middle
    property bool compact: false  // small hardware keys: one thing to read, in small type
    property string caption: ""
    property string detail: ""
    Accessible.name: detail ? qsTr("%1: %2").arg(caption).arg(detail) : caption

    contentItem: Item {
        implicitHeight: label.implicitHeight
        Column {
            id: label
            width: parent.width
            // Placed from the container's height, never from padding that changes its own.
            y: Math.max(0, (parent.height - height) / (target.textAtBottom ? 1 : 2))
            spacing: 2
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
                font.pixelSize: target.compact ? 10 : 14
                font.variableAxes: ({ "wght": 600 })
            }
            Text {
                width: parent.width
                visible: !target.compact || target.detail === "+"
                text: target.caption
                textFormat: Text.PlainText
                horizontalAlignment: Text.AlignHCenter
                wrapMode: target.compact ? Text.NoWrap : Text.Wrap
                maximumLineCount: 2
                elide: Text.ElideRight
                color: Theme.textMuted
                font.family: Theme.monoFamily
                font.pixelSize: 10
            }
        }
    }
    leftPadding: 4
    rightPadding: 4
    topPadding: 4
    bottomPadding: 4
    background: Rectangle {
        radius: target.round ? Math.min(width, height) / 2 : 8  // a tall one becomes a pill
        color: target.hovered ? Theme.hover : Theme.raised
        border.width: target.selected || target.visualFocus ? 2 : 1
        border.color: target.selected || target.visualFocus ? Theme.accent : Theme.border
        Behavior on border.color { ColorAnimation { duration: Theme.animationMs } }
    }
}
