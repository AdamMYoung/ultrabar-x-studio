import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: window
    width: 1280
    height: 800
    minimumWidth: 960
    minimumHeight: 620
    visible: true
    title: qsTr("UltraBar X Studio")
    color: Theme.background
    // For the few controls the app style does not draw itself.
    palette.window: Theme.background
    palette.windowText: Theme.text
    palette.button: Theme.surfaceRaised
    palette.buttonText: Theme.text
    palette.base: Theme.surface
    palette.text: Theme.text
    palette.placeholderText: Theme.textMuted
    palette.highlight: Theme.accent
    palette.highlightedText: Theme.accentInk

    property int page: 0
    readonly property var pages: studio.pages
    readonly property var pageKeys: studio.pageKeys

    function show(key) {
        const index = pageKeys.indexOf(key)
        if (index >= 0) page = index
    }
    onPageChanged: entrance.play()

    Binding { target: Theme; property: "highContrast"; value: studio.highContrast }
    Binding { target: Theme; property: "reduceMotion"; value: studio.reduceMotion }

    property bool barHint: false
    Shortcut { sequences: ["Ctrl+K", "Meta+K"]; enabled: studio.onboarded; onActivated: commandBar.open() }
    Repeater {
        model: window.pages
        delegate: Item {
            required property int index
            Shortcut { sequence: "Ctrl+" + (index + 1); enabled: studio.onboarded; onActivated: window.page = index }
        }
    }
    // Integration health changes on its own; re-read it now and then.
    Timer { interval: 3000; running: true; repeat: true; onTriggered: studio.refreshIntegrations() }
    CommandBar {
        id: commandBar
        onChosen: (kind, id) => {
            if (kind === "page") window.show(id)
            else if (kind === "scene") studio.activateScene(id)
            else if (kind === "action") { window.show("automate"); automate.tab = "run"; studio.runAction(id, "") }
        }
    }

    // First-run setup replaces the shell until it is finished.
    Loader {
        objectName: "firstRunLoader"
        anchors.fill: parent
        active: !studio.onboarded
        sourceComponent: FirstRun {
            onFinished: {
                window.show("bar")
                window.barHint = true
                studio.finishOnboarding()
            }
        }
    }

    RowLayout {
        objectName: "shell"
        anchors.fill: parent
        visible: studio.onboarded
        spacing: 0

        NavRail {
            Layout.fillHeight: true
            Layout.preferredWidth: 88
            current: window.page
            titles: window.pages
            keys: window.pageKeys
            onPicked: index => window.page = index
        }
        Rectangle { Layout.fillHeight: true; Layout.preferredWidth: 1; color: Theme.divider }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            HeaderBar {
                Layout.fillWidth: true
                onSearch: commandBar.open()
                onNavigate: key => window.show(key)
            }
            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.divider }

            Rectangle {
                objectName: "previewBanner"
                property bool shown: studio.previewing
                visible: Layout.preferredHeight > 0
                Layout.fillWidth: true
                Layout.preferredHeight: shown ? 52 : 0
                Behavior on Layout.preferredHeight { NumberAnimation { duration: Theme.animationMs; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easing } }
                clip: true
                color: "#1a2230"
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 24
                    anchors.rightMargin: 24
                    spacing: 12
                    UText { text: qsTr("Previewing a scene. It will revert on its own."); Layout.fillWidth: true }
                    Button { text: qsTr("Keep"); onClicked: studio.keepPreview() }
                    Button { text: qsTr("Revert now"); onClicked: studio.revertPreview() }
                }
            }

            Rectangle {
                objectName: "offlineBanner"
                property bool shown: studio.reconnecting
                visible: Layout.preferredHeight > 0
                Layout.fillWidth: true
                Layout.preferredHeight: shown ? 52 : 0
                Behavior on Layout.preferredHeight { NumberAnimation { duration: Theme.animationMs; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easing } }
                clip: true
                color: Theme.warnSurface
                Accessible.role: Accessible.AlertMessage
                Accessible.name: offlineText.text
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 24
                    anchors.rightMargin: 24
                    spacing: 12
                    UText {
                        id: offlineText
                        text: qsTr("Core unreachable. Reconnecting; your scenes and bindings stay on this computer.")
                        color: Theme.warn
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                    }
                    Button { text: qsTr("Stop trying"); onClicked: studio.disconnectDevice() }
                }
            }

            Rise {
                id: entrance
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true

                StackLayout {
                    anchors.fill: parent
                    currentIndex: window.page

                    BarPage { onNavigate: key => window.show(key); hint: window.barHint; onHintDismissed: window.barHint = false }
                    ScenesPage { onNavigate: key => window.show(key) }
                    AutomatePage { id: automate; onNavigate: key => window.show(key) }
                    IntegrationsPage {}
                    PluginsPage {}
                    MetricsPage {}
                    DevicePage {}
                    SettingsPage {}
                }
            }
        }
    }
}
