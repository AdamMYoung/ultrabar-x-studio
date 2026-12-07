import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    // The pickers must match the selected key, not whatever was chosen last.
    property string picked: (item.kind === "key" ? item.serial + "/" + item.index + "/" + item.action : "")
    onPickedChanged: params.reload()  // drop edits left over from another key
    signal navigate(string key)
    property bool hint: false
    signal hintDismissed()
    readonly property var item: barModel.inspector
    property string now: ""

    function isSelected(kind, serial, index) {
        return item.kind === kind && item.serial === serial && item.index === index
    }

    Timer {
        interval: 1000
        running: page.visible
        repeat: true
        triggeredOnStart: true
        onTriggered: page.now = Qt.formatTime(new Date(), "hh:mm")
    }

    RowLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: 24

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: Theme.spacing

            RowLayout {
                spacing: 12
                UText { role: "title"; text: qsTr("Bar") }
                Pill {
                    objectName: "editingContext"
                    tone: barModel.context.scene ? "accent" : "neutral"
                    text: qsTr("Editing %1").arg(barModel.context.name)
                }
            }
            UText {
                Layout.fillWidth: true
                role: "muted"
                wrapMode: Text.Wrap
                text: barModel.context.scene
                      ? qsTr("Changes apply to this scene only. Everything else follows the Base.")
                      : qsTr("Changes become the Base, which every scene follows unless it overrides it.")
            }

            Rectangle {
                objectName: "barHint"
                visible: page.hint
                Layout.fillWidth: true
                Layout.preferredHeight: 48
                radius: Theme.radius
                color: Theme.surfaceRaised
                border.color: Theme.accent
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 14
                    anchors.rightMargin: 8
                    UText { Layout.fillWidth: true; elide: Text.ElideRight; text: qsTr("Select anything on the bar to change what it does.") }
                    Button { text: qsTr("Got it"); onClicked: page.hintDismissed() }
                }
            }

            UCard {
                Layout.fillWidth: true
                id: stage
                // Shrink a long bar to fit; past this it scrolls instead.
                readonly property real fit: Math.max(0.6, Math.min(1, (width - 48) / modulesRow.implicitWidth))
                Layout.preferredHeight: modulesRow.implicitHeight * fit + 48
                Flickable {
                    anchors.fill: parent
                    anchors.margins: 24
                    contentWidth: modulesRow.implicitWidth * stage.fit
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds

                    RowLayout {
                        id: modulesRow
                        objectName: "barPreview"
                        scale: stage.fit
                        transformOrigin: Item.TopLeft
                        spacing: 6

                        // Left of the Core, the Core, right of it, as the user arranged them.
                        Repeater {
                            model: barModel.modules.slice(0, barModel.coreIndex)
                            delegate: moduleDelegate
                        }

                        ModuleBody {
                            name: qsTr("Core")
                            bodyWidth: 300
                            Layout.alignment: Qt.AlignTop
                            RowLayout {
                                anchors.fill: parent
                                anchors.margins: 8
                                spacing: 6
                                Repeater {
                                    model: barModel.slots
                                    delegate: BarTarget {
                                        required property var modelData
                                        required property int index
                                        objectName: "slot" + index
                                        Layout.fillWidth: true
                                        Layout.fillHeight: true
                                        Layout.preferredWidth: 1
                                        detail: modelData.value || (modelData.widget ? "—" : "+")
                                        caption: modelData.name || qsTr("empty")
                                        selected: page.isSelected("slot", "", index)
                                        onClicked: barModel.select("slot", "", index)
                                    }
                                }
                            }
                        }

                        Repeater {
                            model: barModel.modules.slice(barModel.coreIndex)
                            delegate: moduleDelegate
                        }

                        Component {
                            id: moduleDelegate
                            ModuleBody {
                                id: module
                                serial: modelData.serial
                                required property var modelData
                                // A DotKey is two round keys stacked beside an upright pill of
                                // the same width, evenly spaced; a KnobKey is a key in a dial.
                                readonly property bool dot: modelData.kind === "dot_key"
                                readonly property bool knob: modelData.hasKnob
                                name: modelData.name
                                online: modelData.online
                                readonly property int dotSize: 46
                                readonly property int dotGap: 8
                                bodyWidth: dot ? 144 : knob ? 140 : modelData.keys.length > 1
                                           ? 70 * modelData.keys.length + 20 : 128
                                Layout.alignment: Qt.AlignTop

                                BarTarget {
                                    objectName: "knob_" + module.modelData.serial
                                    visible: module.knob
                                    round: true
                                    textAtBottom: true
                                    anchors.centerIn: parent
                                    width: 108
                                    height: 108
                                    caption: module.modelData.knob || qsTr("dial")
                                    selected: page.isSelected("knob", module.modelData.serial, 0)
                                    onClicked: barModel.select("knob", module.modelData.serial, 0)
                                }

                                GridLayout {
                                    readonly property bool fixed: module.knob || module.dot
                                    anchors.fill: fixed ? undefined : parent
                                    anchors.margins: 8
                                    anchors.centerIn: fixed ? parent : undefined
                                    columns: module.dot ? 2 : Math.max(1, module.modelData.keys.length)
                                    rowSpacing: module.dot ? module.dotGap : 6
                                    columnSpacing: module.dot ? module.dotGap : 6
                                    Repeater {
                                        model: module.modelData.keys
                                        delegate: BarTarget {
                                            required property string modelData
                                            required property int index
                                            // DotKey key order as the hardware numbers it.
                                            readonly property var dotNames: [qsTr("tall"), qsTr("bottom"), qsTr("top")]
                                            objectName: "key_" + module.modelData.serial + "_" + index
                                            round: module.knob || module.dot
                                            compact: module.dot
                                            Layout.row: module.dot && index === 1 ? 1 : 0
                                            Layout.column: module.dot ? (index === 0 ? 1 : 0) : index
                                            Layout.rowSpan: module.dot && index === 0 ? 2 : 1
                                            Layout.fillWidth: !module.knob && !module.dot
                                            Layout.fillHeight: !module.knob && !module.dot
                                            Layout.preferredWidth: module.knob ? 58 : module.dot ? module.dotSize : 70
                                            Layout.preferredHeight: module.knob ? 58 : !module.dot ? 80
                                                                    : index === 0 ? 2 * module.dotSize + module.dotGap
                                                                    : module.dotSize
                                            detail: modelData || "+"
                                            caption: module.dot ? dotNames[index]
                                                     : module.knob ? qsTr("key") : qsTr("key %1").arg(index + 1)
                                            selected: page.isSelected("key", module.modelData.serial, index)
                                            onClicked: barModel.select("key", module.modelData.serial, index)
                                        }
                                    }
                                }
                                UText {
                                    anchors.centerIn: parent
                                    visible: module.modelData.kind === "vivo_cube"
                                    role: "title"
                                    text: page.now
                                }
                            }
                        }
                    }
                }
            }
            UText {
                Layout.fillWidth: true
                role: "muted"
                wrapMode: Text.Wrap
                font.pixelSize: Theme.textSmall
                text: studio.connected
                      ? (studio.demoDevice ? qsTr("Demo mode: this device is built in, not your bar.")
                                           : qsTr("Preview of your setup. Studio cannot send the layout to the Core's screens yet."))
                      : qsTr("Connect a device to see its modules.")
            }
            Button {
                visible: !studio.connected
                highlighted: true
                text: qsTr("Connect a device")
                onClicked: page.navigate("device")
            }

            SectionLabel { text: qsTr("Activity") }
            UText {
                visible: activityList.count === 0
                role: "muted"
                text: qsTr("Press a key or turn the dial to see what it runs.")
            }
            ListView {
                id: activityList
                objectName: "activityList"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 6
                model: barModel.activity
                delegate: RowLayout {
                    required property var modelData
                    width: ListView.view.width
                    spacing: 12
                    UText { role: "mono"; text: modelData.time; color: Theme.textMuted }
                    UText { text: modelData.control }
                    UText {
                        Layout.fillWidth: true
                        text: modelData.result
                        color: modelData.failed ? Theme.danger : Theme.textMuted
                        elide: Text.ElideRight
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
                enabled: page.item.kind !== undefined

                SectionLabel { text: qsTr("Inspector") }
                UText {
                    objectName: "inspectorTitle"
                    role: "heading"
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    text: page.item.title || qsTr("Select something on the bar")
                }

                // Where the selected module sits: the bar cannot tell Studio, so say here.
                RowLayout {
                    visible: page.item.canMoveLeft !== undefined
                    Layout.fillWidth: true
                    UText { role: "muted"; text: qsTr("Position"); Layout.fillWidth: true }
                    Button {
                        objectName: "moveLeft"
                        text: "◀"
                        enabled: page.item.canMoveLeft === true
                        Accessible.name: qsTr("Move module left")
                        onClicked: barModel.moveModule(-1)
                    }
                    Button {
                        objectName: "moveRight"
                        text: "▶"
                        enabled: page.item.canMoveRight === true
                        Accessible.name: qsTr("Move module right")
                        onClicked: barModel.moveModule(1)
                    }
                }

                // A screen slot.
                ColumnLayout {
                    visible: page.item.kind === "slot"
                    Layout.fillWidth: true
                    SectionLabel { text: qsTr("Shows") }
                    ComboBox {
                        objectName: "slotWidget"
                        Layout.fillWidth: true
                        model: page.item.choiceNames || []
                        currentIndex: page.item.choices ? page.item.choices.indexOf(page.item.widget) : -1
                        Accessible.name: qsTr("Slot content")
                        onActivated: index => barModel.setWidget(page.item.choices[index])
                    }
                }

                // The dial only turns; each direction is bound on the Automate page.
                ColumnLayout {
                    visible: page.item.kind === "knob"
                    Layout.fillWidth: true
                    spacing: 10
                    SectionLabel { text: qsTr("Turning the dial") }
                    ComboBox {
                        id: dialJob
                        objectName: "dialJob"
                        readonly property var jobs: page.item.jobs || []
                        Layout.fillWidth: true
                        model: jobs.map(j => j.name)
                        currentIndex: jobs.findIndex(j => j.id === page.item.dial)
                        displayText: page.item.dial === "custom" ? qsTr("Your own actions") : currentText
                        Accessible.name: qsTr("What the dial does")
                        onActivated: index => barModel.setDial(jobs[index].id, page.item.step || 5)
                    }
                    // Which output, microphone or light the dial acts on.
                    ColumnLayout {
                        id: dialTargets
                        Layout.fillHeight: false
                        visible: (page.item.targetParam || "") !== ""
                        Layout.fillWidth: true
                        property int revision: 0
                        readonly property string wanted: page.item.targetAction || ""
                        readonly property var field: {
                            revision
                            if (!wanted) return null
                            return forms.fields(wanted, "").find(f => f.name === page.item.targetParam) || null
                        }
                        readonly property bool listed: field !== null && field.type === "list"
                        onWantedChanged: if (wanted) forms.request(wanted)
                        Connections {
                            target: forms
                            function onSuggested(id) { dialTargets.revision++ }
                        }
                        ComboBox {
                            objectName: "dialTarget"
                            visible: dialTargets.listed
                            Layout.fillWidth: true
                            model: dialTargets.listed ? dialTargets.field.labels : []
                            currentIndex: dialTargets.listed ? dialTargets.field.options.indexOf(page.item.target) : -1
                            displayText: currentIndex >= 0 ? currentText : qsTr("Choose")
                            Accessible.name: qsTr("What the dial acts on")
                            onActivated: index => barModel.setDial(page.item.dial, page.item.step, dialTargets.field.options[index])
                        }
                        UText {
                            visible: page.item.targetParam === "entity_id" && !dialTargets.listed
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            role: "muted"
                            text: qsTr("Allow a light on the Integrations page first.")
                        }
                    }
                    RowLayout {
                        visible: (page.item.targetParam || "") !== ""
                        UText { role: "muted"; text: qsTr("Each click changes by") }
                        ComboBox {
                            objectName: "dialStep"
                            readonly property var steps: [1, 2, 5, 10, 20]
                            model: steps.map(s => qsTr("%1%").arg(s))
                            currentIndex: steps.indexOf(page.item.step)
                            Accessible.name: qsTr("Step size")
                            onActivated: index => barModel.setDial(page.item.dial, steps[index], page.item.target)
                        }
                    }
                    UText {
                        Layout.fillWidth: true
                        role: "muted"
                        wrapMode: Text.Wrap
                        text: qsTr("Clockwise goes up, anticlockwise goes down, in every scene.")
                    }
                    Button {
                        objectName: "dialActions"
                        flat: true
                        text: qsTr("Set each direction yourself")
                        onClicked: page.navigate("automate")
                    }
                }

                // A key.
                ColumnLayout {
                    visible: page.item.kind === "key"
                    Layout.fillWidth: true
                    spacing: 10
                    SectionLabel { text: qsTr("When pressed") }
                    ComboBox {
                        id: action
                        objectName: "barAction"
                        Layout.fillWidth: true
                        model: studio.actions
                        textRole: "title"
                        currentIndex: studio.actions.findIndex(a => a.id === page.item.action)
                        displayText: currentIndex >= 0 ? currentText : qsTr("Choose an action")
                        Accessible.name: qsTr("Action")
                    }
                    ParamForm {
                        id: params
                        objectName: "barParams"
                        Layout.fillWidth: true
                        actionId: action.currentIndex >= 0 && action.currentIndex < studio.actions.length
                                  ? studio.actions[action.currentIndex].id : ""
                        initial: page.item.params || ""
                    }
                    RowLayout {
                        Button {
                            objectName: "barSave"
                            highlighted: true
                            text: qsTr("Save")
                            enabled: action.currentIndex >= 0
                            onClicked: barModel.setAction(studio.actions[action.currentIndex].id, params.text())
                        }
                        Button {
                            objectName: "barClear"
                            text: qsTr("Clear")
                            enabled: (page.item.action || "") !== ""
                            onClicked: barModel.setAction("", "")
                        }
                    }
                    Button {
                        flat: true
                        text: qsTr("Long press and double press")
                        onClicked: page.navigate("automate")
                    }
                }

                UText {
                    objectName: "inspectorError"
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    visible: text !== ""
                    color: Theme.warn
                    text: page.item.error || ""
                }
                Button {
                    objectName: "resetToBase"
                    visible: page.item.overridden === true
                    readonly property var labels: ({
                        "slot": qsTr("Use the Base slots"),
                        "key": qsTr("Use the Base keys")
                    })
                    text: labels[page.item.kind] || ""
                    onClicked: barModel.resetToBase()
                }
                Item { Layout.fillHeight: true }
            }
        }
    }
}
