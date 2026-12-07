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

    Rectangle {
        Layout.preferredWidth: body.bodyWidth
        Layout.preferredHeight: 128
        radius: 14
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#e3e5e9" }
            GradientStop { position: 0.55; color: "#b6bac1" }
            GradientStop { position: 1.0; color: "#9a9ea6" }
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
