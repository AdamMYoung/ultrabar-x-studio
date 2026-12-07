import QtQuick
import QtQuick.Templates as T
import ".."

T.ComboBox {
    id: control
    readonly property string labelRole: textRole || "modelData"
    implicitWidth: 170
    implicitHeight: 36
    leftPadding: 12
    rightPadding: 30
    hoverEnabled: true
    font.family: Theme.fontFamily
    font.pixelSize: 13
    opacity: enabled ? 1 : 0.45

    contentItem: Text {
        text: control.displayText
        font: control.font
        color: Theme.text
        textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    indicator: Text {
        x: control.width - width - 12
        anchors.verticalCenter: parent.verticalCenter
        text: "▾"
        color: Theme.textMuted
    }
    background: Rectangle {
        radius: Theme.radius
        color: control.hovered ? Theme.hover : Theme.field
        border.width: control.visualFocus ? 2 : 1
        border.color: control.visualFocus ? Theme.accent : Theme.border
    }
    delegate: T.ItemDelegate {
        required property int index
        required property var model
        width: ListView.view.width
        implicitHeight: 32
        leftPadding: 10
        highlighted: control.highlightedIndex === index
        contentItem: Text {
            text: model[control.labelRole]
            font: control.font
            color: Theme.text
            textFormat: Text.PlainText
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
        background: Rectangle {
            radius: Theme.radius - 4
            color: highlighted ? Theme.surfaceRaised : "transparent"
        }
    }
    popup: T.Popup {
        y: control.height + 4
        width: control.width
        height: Math.min(contentItem.implicitHeight + 12, 280)
        padding: 6
        contentItem: ListView {
            clip: true
            implicitHeight: contentHeight
            model: control.delegateModel
            currentIndex: control.highlightedIndex
        }
        background: Rectangle {
            radius: Theme.radius
            color: Theme.raised
            border.color: Theme.border
        }
        enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.animationMs / 2 } }
    }
}
