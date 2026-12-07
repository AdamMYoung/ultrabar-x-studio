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
    readonly property var pages: studio.pages

    Shortcut { sequences: ["Ctrl+K", "Meta+K"]; onActivated: commandBar.open() }
    Repeater {
        model: window.pages
        delegate: Item {
            required property int index
            Shortcut { sequence: "Ctrl+" + (index + 1); onActivated: window.page = index }
        }
    }
    CommandBar {
        id: commandBar
        onChosen: (kind, id) => {
            if (kind === "page") window.page = parseInt(id)
            else if (kind === "scene") studio.activateScene(id)
            else if (kind === "action") { window.page = 2; studio.runAction(id, "") }
        }
    }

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

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            RowLayout {
                Layout.fillWidth: true
                Layout.margins: 12
                Text { text: "Scene"; color: Theme.textMuted }
                ComboBox {
                    id: sceneBox
                    objectName: "sceneSwitcher"
                    model: studio.scenes
                    textRole: "name"
                    currentIndex: Math.max(0, studio.scenes.findIndex(s => s.active))
                    Accessible.name: "Scene"
                    onActivated: studio.activateScene(studio.scenes[currentIndex].id)
                }
                Item { Layout.fillWidth: true }
                Button { text: "Search  Ctrl+K"; flat: true; onClicked: commandBar.open() }
            }

            Rectangle {
                objectName: "previewBanner"
                property bool shown: studio.previewing
                visible: shown
                Layout.fillWidth: true
                height: visible ? 44 : 0
                color: Theme.accent
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 8
                    Text { text: "Previewing a scene. It will revert on its own."; color: "#1a1100"; Layout.fillWidth: true }
                    Button { text: "Keep"; onClicked: studio.keepPreview() }
                    Button { text: "Revert"; onClicked: studio.revertPreview() }
                }
            }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: window.page

            DevicePage {}
            MetricsPage {}
            ActionsPage {}
            ScenesPage {}
            PluginsPage {}
            UpdatesPage {}
        }
        }
    }
}
