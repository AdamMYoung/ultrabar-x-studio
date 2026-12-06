import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: window
    width: 1100
    height: 700
    visible: true
    title: "UltraBar X Studio"
    color: Theme.background

    property int page: 0
    readonly property var pages: ["Device", "Metrics", "Actions", "Plugins"]

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: 96
            color: Theme.surface

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 8
                spacing: 4
                Repeater {
                    model: window.pages
                    delegate: Button {
                        required property int index
                        required property string modelData
                        Layout.fillWidth: true
                        text: modelData
                        flat: true
                        checked: window.page === index
                        Accessible.name: modelData
                        onClicked: window.page = index
                        contentItem: Text {
                            text: parent.text
                            color: parent.checked ? Theme.text : Theme.textMuted
                            horizontalAlignment: Text.AlignHCenter
                        }
                        background: Rectangle {
                            radius: Theme.radius
                            color: parent.checked ? Theme.surfaceRaised : "transparent"
                            Behavior on color { ColorAnimation { duration: Theme.animationMs } }
                        }
                    }
                }
                Item { Layout.fillHeight: true }
            }
        }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: window.page

            DevicePage {}
            MetricsPage {}
            ActionsPage {}
            PluginsPage {}
        }
    }
}
