import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Every gesture on the bar and what it runs.
Item {
    id: page
    signal navigate(string key)
    // The selected control row, tracked by index so edits survive model refreshes.
    property int selected: -1
    property int flashed: -1
    readonly property var current: selected >= 0 && selected < studio.bindableControls.length
                                   ? studio.bindableControls[selected] : null

    function actionIndex(id) { return studio.actions.findIndex(a => a.id === id) }
    function select(index) {
        selected = index
        const row = studio.bindableControls[index]
        actionBox.currentIndex = actionIndex(row.action)
        params.text = row.params
        studio.loadSuggestions(row.action)
    }
    function actionId() { return actionBox.currentIndex >= 0 ? studio.actions[actionBox.currentIndex].id : "" }

    Connections {
        target: studio
        function onCaptured(index) {
            page.select(index)
            controls.positionViewAtIndex(index, ListView.Contain)
            page.flashed = -1
            page.flashed = index
        }
    }
    onVisibleChanged: if (!visible && studio.capturing) studio.cancelCapture()

    RowLayout {
        anchors.fill: parent
        anchors.margins: 28
        anchors.topMargin: 18
        spacing: Theme.spacing

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 10

            RowLayout {
                spacing: 10
                Button {
                    objectName: "captureControl"
                    text: studio.capturing ? qsTr("Cancel") : qsTr("Pick by pressing")
                    enabled: studio.bindableControls.length > 0
                    onClicked: studio.capturing ? studio.cancelCapture() : studio.captureControl()
                }
                StatusDot { visible: studio.capturing; pulsing: true; tone: Theme.accent }
                UText {
                    Layout.fillWidth: true
                    role: "muted"
                    elide: Text.ElideRight
                    text: studio.capturing ? qsTr("Press or turn something on the bar…")
                          : qsTr("A scene can replace single presses; set that on the Bar page.")
                }
            }

            UCard {
                Layout.fillWidth: true
                Layout.fillHeight: true

                ColumnLayout {
                    anchors.centerIn: parent
                    width: parent.width - 48
                    visible: studio.bindableControls.length === 0
                    spacing: 12
                    UText { Layout.alignment: Qt.AlignHCenter; role: "muted"; text: qsTr("Connect a device to see its controls.") }
                    Button { Layout.alignment: Qt.AlignHCenter; highlighted: true; text: qsTr("Connect a device"); onClicked: page.navigate("device") }
                }

                ListView {
                    id: controls
                    objectName: "controlList"
                    anchors.fill: parent
                    anchors.margins: 6
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    model: studio.bindableControls
                    delegate: ItemDelegate {
                        id: row
                        required property var modelData
                        required property int index
                        readonly property bool broken: studio.attentionActions.indexOf(modelData.action) >= 0
                        width: ListView.view.width
                        height: 58
                        highlighted: page.selected === index
                        Accessible.name: qsTr("%1, %2: %3").arg(modelData.who).arg(modelData.gestureText).arg(modelData.title || qsTr("nothing bound"))
                        onClicked: page.select(index)

                        contentItem: RowLayout {
                            spacing: 14
                            Column {
                                Layout.preferredWidth: 150
                                spacing: 2
                                UText { text: row.modelData.who }
                                SectionLabel { text: row.modelData.gestureText }
                            }
                            UText { role: "muted"; text: "→" }
                            UText {
                                Layout.fillWidth: true
                                elide: Text.ElideRight
                                color: row.modelData.title ? Theme.text : Theme.textMuted
                                text: row.modelData.title || qsTr("Nothing")
                            }
                            Pill { visible: row.broken; tone: "warn"; text: qsTr("Reconnect needed") }
                            Pill { visible: row.modelData.replacedBy !== ""; text: qsTr("%1 replaces this").arg(row.modelData.replacedBy) }
                            Button {
                                visible: row.modelData.action !== ""
                                text: qsTr("Test")
                                Accessible.name: qsTr("Test %1").arg(row.modelData.who)
                                onClicked: studio.testBinding(row.modelData.action, row.modelData.params)
                            }
                        }

                        // Shows which row a physical press picked.
                        Rectangle {
                            anchors.fill: parent
                            radius: Theme.radius
                            color: Theme.accent
                            opacity: 0
                            NumberAnimation on opacity {
                                running: page.flashed === row.index && Theme.riseMs > 0
                                from: 0.35
                                to: 0
                                duration: Theme.riseMs * 2
                            }
                        }
                    }
                }
            }
        }

        UCard {
            Layout.preferredWidth: page.width < 960 ? 280 : 340
            Layout.fillHeight: true

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 18
                spacing: 12
                enabled: page.current !== null

                SectionLabel { text: qsTr("Binding") }
                UText {
                    Layout.fillWidth: true
                    role: "heading"
                    wrapMode: Text.Wrap
                    text: page.current ? page.current.label : qsTr("Choose a control")
                }
                ComboBox {
                    id: actionBox
                    objectName: "bindingAction"
                    Layout.fillWidth: true
                    model: studio.actions
                    textRole: "title"
                    Accessible.name: qsTr("Action")
                    onActivated: studio.loadSuggestions(page.actionId())
                }
                TextField {
                    id: params
                    objectName: "bindingParams"
                    Layout.fillWidth: true
                    placeholderText: qsTr("key=value key2=value2")
                    Accessible.name: qsTr("Parameters")
                }
                Repeater {
                    model: Object.keys(studio.suggestions)
                    delegate: RowLayout {
                        required property string modelData
                        UText { role: "muted"; text: modelData }
                        ComboBox {
                            Layout.fillWidth: true
                            model: studio.suggestions[modelData] || []
                            Accessible.name: modelData
                            onActivated: {
                                const others = params.text.split(" ").filter(p => p && !p.startsWith(modelData + "="))
                                others.push(modelData + "=" + currentText)
                                params.text = others.join(" ")
                            }
                        }
                    }
                }
                RowLayout {
                    Button {
                        objectName: "saveBinding"
                        highlighted: true
                        text: qsTr("Save")
                        enabled: actionBox.currentIndex >= 0
                        onClicked: studio.saveBinding(page.current.serial, page.current.control, page.current.gesture, page.actionId(), params.text)
                    }
                    Button {
                        text: qsTr("Test")
                        enabled: actionBox.currentIndex >= 0
                        onClicked: studio.testBinding(page.actionId(), params.text)
                    }
                    Button {
                        text: qsTr("Remove")
                        enabled: page.current !== null && page.current.action !== ""
                        onClicked: studio.removeBinding(page.current.serial, page.current.control, page.current.gesture)
                    }
                }
                UText {
                    objectName: "bindingStatus"
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    color: studio.bindingFailed ? Theme.danger : Theme.ok
                    text: studio.bindingStatus
                }
                Item { Layout.fillHeight: true }
            }
        }
    }
}
