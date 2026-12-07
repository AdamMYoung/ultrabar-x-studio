import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Pickers for an action's parameters; each choice is written into the text field.
ColumnLayout {
    id: pickers
    required property var field
    spacing: 8
    Repeater {
        model: Object.keys(studio.suggestions)
        delegate: RowLayout {
            required property string modelData
            UText { role: "muted"; text: modelData }
            ComboBox {
                objectName: "suggest_" + modelData
                Layout.fillWidth: true
                model: studio.suggestionLabels[modelData] || []
                currentIndex: -1
                displayText: currentIndex >= 0 ? currentText : qsTr("Choose")
                Accessible.name: modelData
                onActivated: index => {
                    const others = pickers.field.text.split(" ").filter(p => p && !p.startsWith(modelData + "="))
                    others.push(modelData + "=" + studio.suggestions[modelData][index])
                    pickers.field.text = others.join(" ")
                }
            }
        }
    }
}
