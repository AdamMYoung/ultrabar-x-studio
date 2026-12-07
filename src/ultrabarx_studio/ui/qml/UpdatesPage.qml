import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The Updates card on the Settings page.
UCard {
    implicitHeight: column.implicitHeight + 36

    ColumnLayout {
        id: column
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 18
        spacing: 10

        SectionLabel { text: qsTr("Updates") }
        UText { role: "muted"; text: qsTr("Version %1 (%2)").arg(studio.updates.current).arg(studio.updates.channel) }
        UText { objectName: "updateNote"; Layout.fillWidth: true; role: "muted"; wrapMode: Text.Wrap; text: settingsModel.updateNote }
        Switch {
            objectName: "automaticUpdates"
            text: qsTr("Check GitHub for new releases automatically")
            checked: studio.updates.automatic
            enabled: !studio.updates.development
            onToggled: studio.setAutomaticUpdates(checked)
        }
        Switch {
            objectName: "prereleases"
            text: qsTr("Include pre-releases")
            checked: studio.updates.prerelease
            enabled: !studio.updates.development
            onToggled: studio.setPrereleases(checked)
        }
        RowLayout {
            spacing: 10
            Button {
                objectName: "checkUpdates"
                text: qsTr("Check now")
                enabled: !studio.updates.checking
                onClicked: studio.checkForUpdates()
            }
            StatusDot { visible: studio.updates.checking; pulsing: true; tone: Theme.accent }
            UText {
                objectName: "updateStatus"
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                color: studio.updates.failed ? Theme.danger : Theme.text
                text: studio.updates.status
            }
        }
        UText { objectName: "updateHint"; Layout.fillWidth: true; wrapMode: Text.Wrap; visible: text !== ""; color: Theme.accent; text: studio.updates.hint }
        // Release notes and links come from the network: always show them as plain text.
        UText { Layout.fillWidth: true; visible: text !== ""; role: "mono"; elide: Text.ElideRight; text: studio.updates.url }
        TextEdit {
            objectName: "releaseNotes"
            Layout.fillWidth: true
            visible: text !== ""
            text: studio.updates.notes
            textFormat: TextEdit.PlainText
            readOnly: true
            selectByMouse: true
            wrapMode: TextEdit.Wrap
            color: Theme.textMuted
            selectionColor: Theme.accent
            font.family: Theme.fontFamily
            font.pixelSize: 13
            Accessible.name: qsTr("Release notes")
        }
    }
}
