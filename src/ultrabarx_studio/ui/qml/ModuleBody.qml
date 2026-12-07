import QtQuick
import QtQuick.Layouts

// The aluminium housing every module is drawn in, with its name underneath.
ColumnLayout {
    id: body
    default property alias content: face.data
    property string name: ""
    property bool online: true
    property int bodyWidth: 120
    property string serial: ""
    spacing: 8
    opacity: online ? 1 : 0.45
    Behavior on opacity { NumberAnimation { duration: Theme.animationMs } }

    Aluminium {
        Layout.preferredWidth: body.bodyWidth
        Layout.preferredHeight: 128
        radius: 14
        // Lights up when this module is used, to tell two alike apart.
        Rectangle {
            id: flash
            objectName: "flash"
            anchors.fill: parent
            anchors.margins: -3
            radius: 17
            color: "transparent"
            border.width: 3
            border.color: Theme.accent
            opacity: 0
            SequentialAnimation {
                id: pulse
                PropertyAction { target: flash; property: "opacity"; value: 1 }
                PauseAnimation { duration: 500 }
                NumberAnimation { target: flash; property: "opacity"; to: 0; duration: Theme.animationMs * 2 }
            }
            Connections {
                target: barModel
                function onTouched(used) { if (body.serial !== "" && used === body.serial) pulse.restart() }
            }
        }
        Rectangle {
            id: face
            anchors.fill: parent
            anchors.margins: 8
            radius: 9
            color: "#0b0c0f"
        }
    }
    SectionLabel { text: body.name; Layout.alignment: Qt.AlignHCenter }
}
