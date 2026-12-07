import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    property string selected: ""
    property string planned: "" // a not-yet-supported service the user asked about
    readonly property var current: studio.integrations.find(i => i.available && i.id === selected) || null
    // Setup form values live here so health refreshes never wipe what is being typed.
    property var form: ({})
    property var formFields: []
    property bool confirmDisconnect: false

    function choose(id) {
        selected = id
        planned = ""
        confirmDisconnect = false
        form = ({})
        studio.clearIntegrationState()
        // Assigned once per choice, so a health refresh never rebuilds the text fields.
        formFields = current ? current.fields : []
        entrance.restart()
    }

    ScrollView {
        id: scroll
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth

        ColumnLayout {
            x: 28
            y: 28
            width: Math.min(1100, scroll.availableWidth - 56)
            spacing: 18

            UText { role: "title"; text: qsTr("Integrations") }
            UText {
                Layout.fillWidth: true
                role: "muted"
                wrapMode: Text.Wrap
                text: qsTr("Connect once, then choose exactly what your bar may control. Each one shows what uses it before you disconnect.")
            }

            Flow {
                Layout.fillWidth: true
                spacing: 12
                Repeater {
                    objectName: "integrationList"
                    model: studio.integrations
                    delegate: Button {
                        id: card
                        required property var modelData
                        readonly property bool chosen: modelData.available ? page.selected === modelData.id
                                                                          : page.planned === modelData.name
                        width: 200
                        padding: 14
                        implicitHeight: cardColumn.implicitHeight + 28
                        Accessible.name: qsTr("%1, %2").arg(modelData.name).arg(modelData.state)
                        onClicked: {
                            if (modelData.available) page.choose(modelData.id)
                            else { page.selected = ""; page.planned = modelData.name; entrance.restart() }
                        }
                        contentItem: Column {
                            id: cardColumn
                            spacing: 10
                            opacity: card.modelData.available ? 1 : 0.6
                            UText { text: card.modelData.name; font.pixelSize: 15; font.variableAxes: ({ "wght": 600 }) }
                            Pill {
                                tone: card.modelData.attention ? "warn" : card.modelData.configured ? "ok" : "neutral"
                                text: card.modelData.state
                            }
                        }
                        background: Rectangle {
                            radius: Theme.cardRadius
                            color: card.chosen ? Theme.surfaceRaised : card.hovered ? Theme.hover : Theme.surface
                            border.width: card.visualFocus ? 2 : 1
                            border.color: card.visualFocus || card.chosen ? Theme.accent : Theme.cardBorder
                            Behavior on color { ColorAnimation { duration: Theme.animationMs } }
                        }
                    }
                }
            }

            UCard {
                id: detail
                Layout.fillWidth: true
                Layout.preferredHeight: detailColumn.implicitHeight + 44
                visible: page.current !== null || page.planned !== ""
                NumberAnimation on opacity { id: entrance; running: false; from: 0; to: 1; duration: Theme.riseMs }

                ColumnLayout {
                    id: detailColumn
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.margins: 22
                    spacing: 12

                    UText { role: "heading"; text: page.current ? page.current.name : page.planned }
                    UText {
                        visible: page.planned !== ""
                        Layout.fillWidth: true
                        role: "muted"
                        wrapMode: Text.Wrap
                        text: qsTr("Not part of this build. It would arrive as a plugin that declares its own permissions, as Home Assistant does.")
                    }

                    ColumnLayout {
                        visible: page.current !== null
                        Layout.fillWidth: true
                        spacing: 12

                        UText {
                            Layout.fillWidth: true
                            visible: text !== ""
                            wrapMode: Text.Wrap
                            color: Theme.warn
                            text: page.current ? page.current.message : ""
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
                            spacing: 10
                            Button {
                                objectName: "connectIntegration"
                                highlighted: true
                                enabled: !studio.integrationBusy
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
                            StatusDot { visible: studio.integrationBusy; pulsing: true; tone: Theme.accent }
                            UText {
                                objectName: "integrationStatus"
                                Layout.fillWidth: true
                                wrapMode: Text.Wrap
                                color: studio.integrationFailed ? Theme.danger : studio.integrationBusy ? Theme.textMuted : Theme.ok
                                text: studio.integrationStatus
                            }
                        }
                        UText {
                            visible: page.confirmDisconnect
                            color: Theme.warn
                            text: qsTr("Scenes or bindings listed below will stop working.")
                        }

                        SectionLabel { text: qsTr("Used by") }
                        UText {
                            objectName: "usedBy"
                            Layout.fillWidth: true
                            role: "muted"
                            wrapMode: Text.Wrap
                            text: !page.current ? ""
                                  : page.current.usedByScenes.concat(page.current.usedByBindings).join(", ") || qsTr("Nothing yet")
                        }

                        SectionLabel { text: qsTr("Allowed to control") }
                        RowLayout {
                            TextField {
                                id: query
                                Layout.fillWidth: true
                                placeholderText: qsTr("Search")
                                Accessible.name: qsTr("Search")
                                onAccepted: studio.searchResources(page.selected, text)
                            }
                            Button { text: qsTr("Search"); onClicked: studio.searchResources(page.selected, query.text) }
                        }
                        UText {
                            objectName: "resourcesState"
                            visible: text !== ""
                            role: "muted"
                            readonly property var messages: ({
                                "idle": qsTr("Search to choose what may be controlled."),
                                "loading": qsTr("Searching…"),
                                "empty": qsTr("Nothing matched."),
                                "error": qsTr("The search did not work.")
                            })
                            text: messages[studio.resourcesState] || ""
                        }
                        ListView {
                            objectName: "resourceList"
                            Layout.fillWidth: true
                            Layout.preferredHeight: Math.min(contentHeight, 240)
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
                }
            }
            Item { Layout.preferredHeight: 28 }
        }
    }
}
