import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// One setup in the scene list.
Button {
    id: card
    property string sceneId: ""
    property string name: ""
    property string subtitle: ""
    property var chips: []
    property bool active: false
    property bool selected: false
    property bool warning: false
    padding: 12
    implicitHeight: column.implicitHeight + topPadding + bottomPadding
    Accessible.name: active ? qsTr("%1, active").arg(name) : name
    Accessible.description: subtitle

    contentItem: ColumnLayout {
        id: column
        spacing: 8
        RowLayout {
            UText { Layout.fillWidth: true; text: card.name; elide: Text.ElideRight; font.pixelSize: 15; font.variableAxes: ({ "wght": 600 }) }
            Pill { visible: card.active; tone: "accent"; text: qsTr("Active") }
        }
        MiniBar {
            // The two reads before the call make the thumbnail follow edits.
            preview: (studio.sceneDetails, barModel.modules, barModel.miniature(card.sceneId))
        }
        Flow {
            Layout.fillWidth: true
            visible: card.chips.length > 0
            spacing: 5
            Repeater {
                model: card.chips
                delegate: Pill {
                    required property string modelData
                    text: modelData
                }
            }
        }
        UText {
            Layout.fillWidth: true
            role: "muted"
            font.pixelSize: Theme.textSmall
            elide: Text.ElideRight
            color: card.warning ? Theme.warn : Theme.textMuted
            text: card.subtitle
        }
    }
    background: Rectangle {
        radius: Theme.cardRadius
        color: card.selected ? Theme.surfaceRaised : card.hovered ? Theme.hover : Theme.surface
        border.width: card.visualFocus ? 2 : 1
        border.color: card.visualFocus || card.selected ? Theme.accent : Theme.cardBorder
        Behavior on color { ColorAnimation { duration: Theme.animationMs } }
        Behavior on border.color { ColorAnimation { duration: Theme.animationMs } }
    }
}
