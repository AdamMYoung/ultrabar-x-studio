import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    property string selected: ""
    readonly property var current: studio.integrations.find(i => i.available && i.id === selected) || null
    // Setup form values live here so health refreshes never wipe what is being typed.
    property var form: ({})
    property var formFields: []
    property bool confirmDisconnect: false

    function choose(id) {
        selected = id
        confirmDisconnect = false
        form = ({})
        // Assigned once per choice, so a health refresh never rebuilds the text fields.
        formFields = current ? current.fields : []
    }

    RowLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: Theme.spacing

        ColumnLayout {
            Layout.preferredWidth: 300
            Layout.fillHeight: true
            Text { text: qsTr("Integrations"); color: Theme.text; font.pixelSize: 30; font.weight: Font.DemiBold }
            ListView {
                objectName: "integrationList"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                model: studio.integrations
                delegate: ItemDelegate {
                    required property var modelData
                    width: ListView.view.width
                    enabled: modelData.available
                    highlighted: modelData.available && page.selected === modelData.id
                    text: qsTr("%1  ·  %2").arg(modelData.name).arg(modelData.state)
                    onClicked: page.choose(modelData.id)
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignTop
            visible: page.current !== null
            spacing: 10

            Text { text: page.current ? page.current.name : ""; color: Theme.text; font.pixelSize: 18 }
            Text {
                text: page.current ? page.current.message : ""
                color: Theme.warn
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Repeater {
                model: page.formFields
                delegate: TextField {
                    required property var modelData
                    Layout.fillWidth: true
                    placeholderText: modelData.label
                    echoMode: modelData.secret ? TextInput.Password : TextInput.Normal
                    Accessible.name: modelData.label
                    onTextChanged: page.form[modelData.name] = text
                }
            }
            RowLayout {
                Button {
                    objectName: "connectIntegration"
                    text: page.current && page.current.attention ? qsTr("Reconnect") : qsTr("Save and test")
                    onClicked: studio.connectIntegration(page.selected, page.form)
                }
                Button {
                    text: page.confirmDisconnect ? qsTr("Disconnect anyway") : qsTr("Disconnect")
                    enabled: page.current !== null && page.current.configured === true
                    onClicked: {
                        const used = page.current.usedByScenes.length + page.current.usedByBindings.length
                        if (used > 0 && !page.confirmDisconnect) { page.confirmDisconnect = true; return }
                        page.confirmDisconnect = false
                        studio.disconnectIntegration(page.selected)
                    }
                }
            }
            Text {
                visible: page.confirmDisconnect
                text: qsTr("Scenes or bindings listed below will stop working.")
                color: Theme.warn
            }
            Text { text: studio.integrationStatus; color: Theme.textMuted; textFormat: Text.PlainText; wrapMode: Text.Wrap; Layout.fillWidth: true }

            Text { text: qsTr("Used by"); color: Theme.text }
            Text {
                objectName: "usedBy"
                color: Theme.textMuted
                text: !page.current ? ""
                      : page.current.usedByScenes.concat(page.current.usedByBindings).join(", ") || qsTr("Nothing yet")
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }

            Text { text: qsTr("Allowed to control"); color: Theme.text }
            RowLayout {
                TextField { id: query; placeholderText: qsTr("Search"); Accessible.name: qsTr("Search") }
                Button { text: qsTr("Search"); onClicked: studio.searchResources(page.selected, query.text) }
            }
            ListView {
                objectName: "resourceList"
                Layout.fillWidth: true
                Layout.preferredHeight: 200
                clip: true
                model: studio.resources
                delegate: CheckBox {
                    required property var modelData
                    text: qsTr("%1 (%2)").arg(modelData.name).arg(modelData.id)
                    checked: modelData.allowed
                    onToggled: studio.allowResource(page.selected, modelData.id, checked)
                }
            }
        }
        Item { Layout.fillWidth: true; visible: page.current === null }
    }
}
