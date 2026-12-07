import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: window
    width: 1100
    height: 700
    visible: true
    title: qsTr("UltraBar X Studio")
    color: Theme.background
    // Controls follow the theme; without this, flat buttons draw dark text on the dark window.
    palette.window: Theme.background
    palette.windowText: Theme.text
    palette.button: Theme.surfaceRaised
    palette.buttonText: Theme.text
    palette.base: Theme.surface
    palette.text: Theme.text
    palette.placeholderText: Theme.textMuted
    palette.highlight: Theme.accent
    palette.highlightedText: "#1a1100"

    property int page: 0
    Binding { target: Theme; property: "highContrast"; value: studio.highContrast }
    Binding { target: Theme; property: "reduceMotion"; value: studio.reduceMotion }
    readonly property var pages: studio.pages

    Shortcut { sequences: ["Ctrl+K", "Meta+K"]; onActivated: commandBar.open() }
    Repeater {
        model: window.pages
        delegate: Item {
            required property int index
            Shortcut { sequence: "Ctrl+" + (index + 1); onActivated: window.page = index }
        }
    }
    // Integration health changes on its own; re-read it now and then.
    Timer { interval: 3000; running: true; repeat: true; onTriggered: studio.refreshIntegrations() }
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
                            border.width: parent.visualFocus ? 2 : 0
                            border.color: Theme.accent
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
                Text { text: qsTr("Scene"); color: Theme.textMuted }
                ComboBox {
                    id: sceneBox
                    objectName: "sceneSwitcher"
                    model: studio.scenes
                    textRole: "name"
                    currentIndex: Math.max(0, studio.scenes.findIndex(s => s.active))
                    Accessible.name: qsTr("Scene")
                    onActivated: studio.activateScene(studio.scenes[currentIndex].id)
                }
                Item { Layout.fillWidth: true }
                CheckBox {
                    objectName: "highContrast"
                    text: qsTr("High contrast")
                    checked: studio.highContrast
                    onToggled: studio.setHighContrast(checked)
                }
                CheckBox {
                    objectName: "reduceMotion"
                    text: qsTr("Reduce motion")
                    checked: studio.reduceMotion
                    onToggled: studio.setReduceMotion(checked)
                }
                Button { text: qsTr("Search  Ctrl+K"); flat: true; onClicked: commandBar.open() }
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
                    Text { text: qsTr("Previewing a scene. It will revert on its own."); color: "#1a1100"; Layout.fillWidth: true }
                    Button { text: qsTr("Keep"); onClicked: studio.keepPreview() }
                    Button { text: qsTr("Revert"); onClicked: studio.revertPreview() }
                }
            }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: window.page

            DevicePage {}
            MetricsPage {}
            ActionsPage {}
            BindingsPage {}
            ScenesPage {}
            IntegrationsPage {}
            PluginsPage {}
            UpdatesPage {}
        }
        }
    }
}
