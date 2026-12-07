import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// One labelled field per parameter of an action; text() gives what to save.
ColumnLayout {
    id: form
    property string actionId: ""
    property string initial: ""
    property var fields: []
    property var values: ({})
    spacing: 8

    function show(params) {
        const rows = forms.fields(actionId, params)
        const filled = {}
        rows.forEach(f => filled[f.name] = f.value)
        values = filled
        fields = rows
    }
    function reload() {
        show(initial)
        forms.request(actionId)
    }
    function text() { return forms.text(values) }

    onActionIdChanged: reload()
    onInitialChanged: reload()
    Connections {
        target: forms
        // Late choices must not undo what was already picked or typed.
        function onSuggested(id) { if (id === form.actionId) form.show(form.text()) }
    }
    Connections {
        target: studio
        function onActionsChanged() { form.reload() }
    }

    Repeater {
        model: form.fields
        delegate: ColumnLayout {
            id: field
            required property var modelData
            readonly property bool listed: modelData.type === "list"
            readonly property bool plain: modelData.type === "text"
            readonly property int found: listed ? modelData.options.indexOf(modelData.value) : -1
            // "Something else" is picked, or the saved value is not one of the options.
            property bool typing: modelData.other && found < 0 && modelData.value !== ""
            property int chosen: found
            function keep(value) { form.values[modelData.name] = value }
            Layout.fillWidth: true
            spacing: 4

            UText { role: "muted"; text: field.modelData.label }
            ComboBox {
                objectName: "pick_" + field.modelData.name
                visible: field.listed
                Layout.fillWidth: true
                model: field.modelData.other ? field.modelData.labels.concat([qsTr("Something else…")])
                                             : field.modelData.labels
                currentIndex: field.typing ? field.modelData.options.length : field.chosen
                displayText: currentIndex >= 0 ? currentText : qsTr("Choose")
                Accessible.name: field.modelData.label
                onActivated: index => {
                    field.chosen = index
                    field.typing = index >= field.modelData.options.length
                    field.keep(field.typing ? typed.text : field.modelData.options[index])
                }
            }
            TextField {
                id: typed
                objectName: "type_" + field.modelData.name
                visible: field.plain || field.typing
                Layout.fillWidth: true
                text: field.plain || field.typing ? field.modelData.value : ""
                echoMode: field.modelData.secret ? TextInput.Password : TextInput.Normal
                Accessible.name: field.modelData.label
                onTextEdited: field.keep(text)
            }
            SpinBox {
                objectName: "number_" + field.modelData.name
                visible: field.modelData.type === "number"
                from: field.modelData.minimum
                to: field.modelData.maximum
                value: field.modelData.type === "number" ? Number(field.modelData.value) : 0
                editable: true
                Accessible.name: field.modelData.label
                onValueModified: field.keep(String(value))
            }
            UText {
                visible: field.modelData.help !== "" && typed.visible
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                role: "muted"
                font.pixelSize: Theme.textSmall
                text: field.modelData.help
            }
        }
    }
}
