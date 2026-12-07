import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: Theme.spacing
        Text { text: qsTr("Updates"); color: Theme.text; font.pixelSize: 30; font.weight: Font.DemiBold }
        Text { text: qsTr("Version %1 (%2)").arg(studio.updates.current).arg(studio.updates.channel); color: Theme.textMuted }

        CheckBox {
            objectName: "automaticUpdates"
            text: qsTr("Check GitHub for new releases automatically")
            checked: studio.updates.automatic
            enabled: !studio.updates.development
            onToggled: studio.setAutomaticUpdates(checked)
            palette.windowText: Theme.text
        }
        CheckBox {
            objectName: "prereleases"
            text: qsTr("Include pre-releases")
            checked: studio.updates.prerelease
            enabled: !studio.updates.development
            onToggled: studio.setPrereleases(checked)
            palette.windowText: Theme.text
        }
        Button { objectName: "checkUpdates"; text: qsTr("Check now"); onClicked: studio.checkForUpdates() }
        Text { objectName: "updateStatus"; text: studio.updates.status; color: Theme.text }
        Text { objectName: "updateHint"; text: studio.updates.hint; color: Theme.accent }
        // Release notes and links come from the network: always show them as plain text.
        Text { text: studio.updates.url; textFormat: Text.PlainText; color: Theme.textMuted }
        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            TextArea {
                objectName: "releaseNotes"
                text: studio.updates.notes
                textFormat: TextEdit.PlainText
                readOnly: true
                wrapMode: TextEdit.Wrap
                color: Theme.textMuted
                Accessible.name: qsTr("Release notes")
            }
        }
    }
}
