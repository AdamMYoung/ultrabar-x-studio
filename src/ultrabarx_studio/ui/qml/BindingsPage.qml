import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    // The selected control row, tracked by index so edits survive model refreshes.
    property int selected: -1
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
        function onCaptured(index) { page.select(index); controls.positionViewAtIndex(index, ListView.Contain) }
    }
    onVisibleChanged: if (!visible && studio.capturing) studio.cancelCapture()

    RowLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: Theme.spacing

        ColumnLayout {
            Layout.fillHeight: true
            Layout.preferredWidth: 420
            Text { text: qsTr("Bindings"); color: Theme.text; font.pixelSize: 30; font.weight: Font.DemiBold }
            Text {
                visible: studio.bindableControls.length === 0
                text: qsTr("Connect a device to see its controls.")
                color: Theme.textMuted
            }
            Button {
                objectName: "captureControl"
                text: studio.capturing ? qsTr("Cancel") : qsTr("Pick by pressing")
                enabled: studio.bindableControls.length > 0
                onClicked: studio.capturing ? studio.cancelCapture() : studio.captureControl()
            }
            ListView {
                id: controls
                objectName: "controlList"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                model: studio.bindableControls
                delegate: ItemDelegate {
                    required property var modelData
                    required property int index
                    width: ListView.view.width
                    text: studio.attentionActions.indexOf(modelData.action) >= 0
                          ? qsTr("%1  →  %2 (reconnect needed)").arg(modelData.label).arg(modelData.action)
                          : modelData.action ? qsTr("%1  →  %2").arg(modelData.label).arg(modelData.action) : modelData.label
                    highlighted: page.selected === index
                    onClicked: page.select(index)
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignTop
            spacing: Theme.spacing
            enabled: page.current !== null

            Text { text: page.current ? page.current.label : qsTr("Choose a control"); color: Theme.text; font.pixelSize: 18 }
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
                    Text { text: modelData; color: Theme.textMuted }
                    ComboBox {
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
            Text { objectName: "bindingStatus"; text: studio.bindingStatus; color: Theme.textMuted; wrapMode: Text.Wrap; Layout.fillWidth: true }
        }
    }
}
