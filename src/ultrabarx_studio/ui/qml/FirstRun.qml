import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Find a device, pick a starting scene, optionally connect Home Assistant.
Item {
    id: setup
    objectName: "firstRun"
    signal finished()
    property int step: 0
    property string template: ""
    property string sceneName: ""
    property var form: ({})
    readonly property var homeAssistant: studio.integrations.find(i => i.available && i.id === "home_assistant") || null
    readonly property var stepNames: [qsTr("Find your bar"), qsTr("Starting point"), qsTr("Smart home"), qsTr("Done")]
    readonly property var templates: [
        { "id": "monitoring", "name": qsTr("Monitoring"), "detail": qsTr("CPU, memory and a clock in the Core's slots.") },
        { "id": "focus", "name": qsTr("Focus"), "detail": qsTr("Sets the dial to volume. Saved now; the dial setting is not applied yet.") }
    ]

    function go(next) {
        step = next
        entrance.play()
    }
    // Creates the chosen scene once, even if the user goes back and forward again.
    function applyTemplate() {
        const chosen = templates.find(t => t.id === template)
        if (chosen && sceneName === "") {
            sceneEditor.create(chosen.id, chosen.name)
            sceneName = sceneEditor.scene.name
            studio.activateScene(sceneEditor.scene.id)
        }
        go(2)
    }

    // The window is built before the event loop that runs the search has started, so ask
    // from a timer and keep asking until a search has actually begun.
    Timer {
        interval: 200
        repeat: true
        running: !studio.connected && !studio.connecting && !studio.searched
        onTriggered: studio.searchDevices()
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: 260
            color: Theme.surface
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 28
                spacing: 18
                UText { role: "heading"; text: qsTr("UltraBar X Studio") }
                Repeater {
                    model: setup.stepNames
                    delegate: RowLayout {
                        required property string modelData
                        required property int index
                        spacing: 12
                        Rectangle {
                            implicitWidth: 28
                            implicitHeight: 28
                            radius: 14
                            color: index < setup.step ? Theme.ok : index === setup.step ? Theme.accent : Theme.surfaceRaised
                            Behavior on color { ColorAnimation { duration: Theme.animationMs } }
                            UText {
                                anchors.centerIn: parent
                                text: index < setup.step ? "✓" : String(index + 1)
                                color: index <= setup.step ? Theme.accentInk : Theme.textSoft
                                font.pixelSize: 12
                            }
                        }
                        UText { text: modelData; color: index <= setup.step ? Theme.text : Theme.textMuted }
                    }
                }
                Item { Layout.fillHeight: true }
            }
        }

        Rise {
            id: entrance
            Layout.fillWidth: true
            Layout.fillHeight: true

            ColumnLayout {
                x: 48
                y: 48
                width: Math.min(620, parent.width - 96)
                spacing: Theme.spacing

                // 1. The device.
                ColumnLayout {
                    visible: setup.step === 0
                    Layout.fillWidth: true
                    spacing: 12
                    UText { role: "title"; text: qsTr("Let's find your bar") }
                    UText { Layout.fillWidth: true; role: "muted"; wrapMode: Text.Wrap; text: qsTr("Make sure the Core is powered on and on the same network as this computer.") }
                    DemoNotice { Layout.fillWidth: true }
                    AdbNotice { Layout.fillWidth: true }
                    RowLayout {
                        visible: studio.connecting
                        spacing: 10
                        StatusDot { pulsing: true; tone: Theme.accent }
                        UText { role: "muted"; text: qsTr("Looking…") }
                    }
                    Repeater {
                        model: studio.foundDevices
                        delegate: Button {
                            required property var modelData
                            Layout.fillWidth: true
                            highlighted: !studio.connected
                            enabled: !studio.connecting && !studio.connected
                            text: studio.connected ? qsTr("Connected to %1").arg(modelData.name)
                                  : qsTr("Connect to %1 (%2, %3)").arg(modelData.name).arg(modelData.serial).arg(modelData.address)
                            onClicked: studio.connectTo(modelData.serial)
                        }
                    }
                    UText {
                        Layout.fillWidth: true
                        visible: studio.searched && studio.foundDevices.length === 0
                        wrapMode: Text.Wrap
                        color: Theme.warn
                        text: qsTr("Nothing answered. Check the Core is on and on the same network, then search again.")
                    }
                    UText { Layout.fillWidth: true; visible: studio.connectFailed; wrapMode: Text.Wrap; color: Theme.danger; text: studio.status }
                    AddressEntry { Layout.fillWidth: true }
                    PairingCard { Layout.fillWidth: true }
                    Button { text: qsTr("Search again"); enabled: !studio.connecting && !studio.connected; onClicked: studio.searchDevices() }
                }

                // 2. A starting scene.
                ColumnLayout {
                    visible: setup.step === 1
                    Layout.fillWidth: true
                    spacing: 12
                    UText { role: "title"; text: qsTr("Pick a starting point") }
                    UText { Layout.fillWidth: true; role: "muted"; wrapMode: Text.Wrap; text: qsTr("This adds your first scene. You can change it later and add more.") }
                    Repeater {
                        model: setup.templates
                        delegate: Button {
                            required property var modelData
                            Layout.fillWidth: true
                            checked: setup.template === modelData.id
                            text: qsTr("%1 — %2").arg(modelData.name).arg(modelData.detail)
                            enabled: setup.sceneName === ""
                            onClicked: setup.template = modelData.id
                            background: Rectangle {
                                implicitHeight: 52
                                radius: Theme.cardRadius
                                color: parent.checked ? Theme.surfaceRaised : parent.hovered ? Theme.hover : Theme.surface
                                border.width: parent.checked || parent.visualFocus ? 2 : 1
                                border.color: parent.checked || parent.visualFocus ? Theme.accent : Theme.cardBorder
                            }
                        }
                    }
                    UText { visible: setup.sceneName !== ""; role: "muted"; text: qsTr("Added the scene %1.").arg(setup.sceneName) }
                }

                // 3. Home Assistant.
                ColumnLayout {
                    visible: setup.step === 2
                    Layout.fillWidth: true
                    spacing: 12
                    UText { role: "title"; text: qsTr("Connect your smart home") }
                    UText { Layout.fillWidth: true; role: "muted"; wrapMode: Text.Wrap; text: qsTr("Optional. Home Assistant lets keys control your lights. You can do this later in Integrations.") }
                    UText { visible: setup.homeAssistant === null; role: "muted"; text: qsTr("The Home Assistant plugin is not running.") }
                    Repeater {
                        // Assigned when the step opens, so refreshes never wipe what is being typed.
                        model: setup.step === 2 && setup.homeAssistant ? setup.homeAssistant.fields.length : 0
                        delegate: TextField {
                            required property int index
                            readonly property var field: setup.homeAssistant.fields[index]
                            Layout.fillWidth: true
                            placeholderText: field.label
                            echoMode: field.secret ? TextInput.Password : TextInput.Normal
                            Accessible.name: field.label
                            onTextChanged: setup.form[field.name] = text
                        }
                    }
                    RowLayout {
                        visible: setup.homeAssistant !== null
                        spacing: 10
                        Button { text: qsTr("Save and test"); enabled: !studio.integrationBusy; onClicked: studio.connectIntegration("home_assistant", setup.form) }
                        StatusDot { visible: studio.integrationBusy; pulsing: true; tone: Theme.accent }
                        UText { Layout.fillWidth: true; wrapMode: Text.Wrap; color: studio.integrationFailed ? Theme.danger : Theme.ok; text: studio.integrationStatus }
                    }
                }

                // 4. Summary.
                ColumnLayout {
                    visible: setup.step === 3
                    Layout.fillWidth: true
                    spacing: 12
                    UText { role: "title"; text: qsTr("You are set") }
                    UText { role: "muted"; text: qsTr("Scene changes can be undone from the top of the window.") }
                    Repeater {
                        model: [
                            { "label": qsTr("Device"), "value": studio.connected ? studio.deviceName : qsTr("Not connected") },
                            { "label": qsTr("Scene"), "value": setup.sceneName || qsTr("None yet") },
                            { "label": qsTr("Home Assistant"), "value": setup.homeAssistant ? setup.homeAssistant.state : qsTr("Not available") }
                        ]
                        delegate: RowLayout {
                            required property var modelData
                            SectionLabel { text: modelData.label; Layout.preferredWidth: 150 }
                            UText { text: modelData.value }
                        }
                    }
                }

                RowLayout {
                    Layout.topMargin: 12
                    spacing: 10
                    Button { objectName: "setupBack"; visible: setup.step > 0; text: qsTr("Back"); onClicked: setup.go(setup.step - 1) }
                    Button { objectName: "setupSkip"; visible: setup.step === 1 || setup.step === 2; flat: true; text: qsTr("Skip"); onClicked: setup.go(setup.step + 1) }
                    Button {
                        objectName: "setupNext"
                        highlighted: true
                        text: setup.step === 3 ? qsTr("Open Studio") : qsTr("Continue")
                        // Only the device is required.
                        enabled: setup.step === 0 ? studio.connected
                                 : setup.step === 1 ? setup.template !== "" || setup.sceneName !== "" : true
                        onClicked: {
                            if (setup.step === 1) setup.applyTemplate()
                            else if (setup.step === 3) setup.finished()
                            else setup.go(setup.step + 1)
                        }
                    }
                }
            }
        }
    }
}
