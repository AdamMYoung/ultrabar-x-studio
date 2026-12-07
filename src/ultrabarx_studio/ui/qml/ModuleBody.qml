import QtQuick
import QtQuick.Layouts

// The aluminium housing every module is drawn in, with its name underneath.
ColumnLayout {
    id: body
    default property alias content: face.data
    property string name: ""
    property bool online: true
    property int bodyWidth: 120
    spacing: 8
    opacity: online ? 1 : 0.45
    Behavior on opacity { NumberAnimation { duration: Theme.animationMs } }

    Aluminium {
        Layout.preferredWidth: body.bodyWidth
        Layout.preferredHeight: 128
        radius: 14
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
