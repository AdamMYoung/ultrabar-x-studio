import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    // Plugin waiting for the user to confirm enabling (permission review) or disabling.
    property var pending: null
    property bool enabling: false

    function ask(plugin, enable) {
        pending = plugin
        enabling = enable
        if (!enable && plugin.usedBy.length === 0) { studio.setPluginEnabled(plugin.id, false); return }
        review.open()
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: Theme.spacing
        Text { text: qsTr("Plugins"); color: Theme.text; font.pixelSize: 30; font.weight: Font.DemiBold }
        Text { text: qsTr("Turning a plugin on or off applies the next time Studio starts."); color: Theme.textMuted }
        ListView {
            objectName: "pluginList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            model: studio.plugins
            spacing: 8
            clip: true
            delegate: Rectangle {
                required property var modelData
                width: ListView.view.width
                height: 76
                radius: Theme.radius
                color: Theme.surface
                border.color: Theme.border
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 14
                    ColumnLayout {
                        Layout.fillWidth: true
                        Text { text: qsTr("%1  v%2").arg(modelData.name).arg(modelData.version); color: Theme.text; textFormat: Text.PlainText }
                        Text { text: modelData.description; color: Theme.textMuted; textFormat: Text.PlainText; elide: Text.ElideRight; Layout.fillWidth: true }
                    }
                    Text {
                        text: modelData.running ? qsTr("Running") : modelData.detail
                        textFormat: Text.PlainText
                        color: modelData.running ? Theme.ok : Theme.warn
                    }
                    Button {
                        text: modelData.needsReview ? qsTr("Review") : modelData.enabled ? qsTr("Disable") : qsTr("Enable")
                        Accessible.name: (modelData.needsReview ? qsTr("Review %1") : modelData.enabled ? qsTr("Disable %1") : qsTr("Enable %1")).arg(modelData.name)
                        onClicked: ask(modelData, !modelData.enabled)
                    }
                }
            }
        }
    }

    Dialog {
        id: review
        objectName: "pluginReview"
        modal: true
        anchors.centerIn: parent
        width: 440
        title: !pending ? "" : enabling ? qsTr("Enable %1?").arg(pending.name) : qsTr("Disable %1?").arg(pending.name)
        standardButtons: Dialog.Ok | Dialog.Cancel
        onAccepted: studio.setPluginEnabled(pending.id, enabling)
        contentItem: Text {
            objectName: "pluginReviewText"
            color: Theme.text
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            text: !pending ? ""
                  : enabling ? qsTr("This plugin will be able to:\n• %1").arg(pending.permissions.join("\n• ") || qsTr("Nothing special"))
                  : qsTr("These stop working:\n• %1").arg(pending.usedBy.join("\n• "))
        }
    }
}
