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
        UText { role: "title"; text: qsTr("Library") }
        UText { role: "muted"; text: qsTr("Turning a plugin on or off applies the next time Studio starts.") }
        UText { visible: studio.plugins.length === 0; role: "muted"; text: qsTr("No plugins are installed.") }
        ListView {
            objectName: "pluginList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.maximumWidth: 1000
            model: studio.plugins
            spacing: 10
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            delegate: UCard {
                required property var modelData
                width: ListView.view.width
                height: row.implicitHeight + 32
                RowLayout {
                    id: row
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.margins: 18
                    spacing: 14
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 4
                        RowLayout {
                            spacing: 8
                            UText { text: modelData.name; font.variableAxes: ({ "wght": 600 }) }
                            UText { role: "mono"; color: Theme.textMuted; text: modelData.version }
                        }
                        UText {
                            Layout.fillWidth: true
                            role: "muted"
                            elide: Text.ElideRight
                            text: modelData.description
                        }
                    }
                    Pill {
                        Layout.maximumWidth: 260
                        clip: true
                        tone: modelData.running ? "ok" : "warn"
                        text: modelData.running ? qsTr("Running") : modelData.detail
                    }
                    Button {
                        highlighted: modelData.needsReview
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
        padding: 20
        title: !pending ? "" : enabling ? qsTr("Enable %1?").arg(pending.name) : qsTr("Disable %1?").arg(pending.name)
        background: Rectangle { radius: Theme.cardRadius; color: Theme.raised; border.color: Theme.border }
        enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.animationMs } }
        header: UText { role: "heading"; text: review.title; padding: 20; bottomPadding: 0; elide: Text.ElideRight }
        contentItem: UText {
            objectName: "pluginReviewText"
            wrapMode: Text.Wrap
            text: !pending ? ""
                  : enabling ? qsTr("This plugin will be able to:\n• %1").arg(pending.permissions.join("\n• ") || qsTr("Nothing special"))
                  : qsTr("These stop working:\n• %1").arg(pending.usedBy.join("\n• "))
        }
        footer: RowLayout {
            spacing: 10
            Item { Layout.fillWidth: true }
            Button { text: qsTr("Cancel"); onClicked: review.reject(); Layout.bottomMargin: 20 }
            Button {
                objectName: "pluginConfirm"
                highlighted: true
                text: enabling ? qsTr("Enable") : qsTr("Disable")
                Layout.rightMargin: 20
                Layout.bottomMargin: 20
                onClicked: review.accept()
            }
        }
        onAccepted: studio.setPluginEnabled(pending.id, enabling)
    }
}
