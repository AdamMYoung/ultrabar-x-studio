import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

// Save the setup to a file, or open one into a draft and review it before applying.
SettingsCard {
    id: card
    title: qsTr("Backups")
    readonly property var draft: settingsModel.draft
    readonly property bool hasDraft: draft.scenes !== undefined

    UText {
        Layout.fillWidth: true
        role: "muted"
        wrapMode: Text.Wrap
        text: qsTr("Scenes, key bindings and appearance. Passwords, integration settings and plugin permissions are never included.")
    }
    RowLayout {
        spacing: 10
        Button { objectName: "saveBackup"; text: qsTr("Save backup…"); onClicked: saveDialog.open() }
        Button { objectName: "openBackup"; text: qsTr("Open backup…"); onClicked: openDialog.open() }
        Button { objectName: "undoRestore"; visible: settingsModel.canUndoRestore; text: qsTr("Undo restore"); onClicked: settingsModel.undoRestore() }
    }
    UText {
        Layout.fillWidth: true
        visible: text !== ""
        wrapMode: Text.Wrap
        color: settingsModel.failed ? Theme.danger : Theme.ok
        text: settingsModel.message
    }
    ColumnLayout {
        objectName: "backupDraft"
        visible: card.hasDraft
        Layout.fillWidth: true
        spacing: 8
        SectionLabel { text: qsTr("In this backup") }
        UText {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: !card.hasDraft ? ""
                  : qsTr("Scenes: %1").arg(card.draft.scenes.join(", ") || qsTr("none"))
        }
        UText { text: !card.hasDraft ? "" : qsTr("Key bindings: %1").arg(card.draft.bindings) }
        UText {
            visible: card.hasDraft && card.draft.runs.length > 0
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: Theme.warn
            text: qsTr("Check these. Your keys and scenes will be able to run them:")
        }
        Repeater {
            model: card.hasDraft ? card.draft.runs : []
            delegate: UText {
                required property string modelData
                Layout.fillWidth: true
                role: "mono"
                wrapMode: Text.WrapAnywhere
                text: modelData
            }
        }
        UText {
            Layout.fillWidth: true
            visible: card.hasDraft && card.draft.automatic.length > 0
            wrapMode: Text.Wrap
            color: Theme.warn
            text: !card.hasDraft ? "" : qsTr("These start by themselves and run actions: %1").arg(card.draft.automatic.join(", "))
        }
        UText {
            Layout.fillWidth: true
            visible: card.hasDraft && card.draft.missing.length > 0
            wrapMode: Text.Wrap
            color: Theme.warn
            text: !card.hasDraft ? "" : qsTr("Not installed here, so they will not run: %1").arg(card.draft.missing.join(", "))
        }
        UText {
            Layout.fillWidth: true
            role: "muted"
            wrapMode: Text.Wrap
            text: qsTr("Applying replaces your current scenes and bindings.")
        }
        RowLayout {
            spacing: 10
            Button { objectName: "applyBackup"; highlighted: true; text: qsTr("Apply"); onClicked: settingsModel.applyDraft() }
            Button { text: qsTr("Discard"); onClicked: settingsModel.discardDraft() }
        }
    }

    FileDialog {
        id: saveDialog
        fileMode: FileDialog.SaveFile
        defaultSuffix: "json"
        nameFilters: [qsTr("Studio backup (*.json)")]
        onAccepted: settingsModel.saveBackup(selectedFile)
    }
    FileDialog {
        id: openDialog
        fileMode: FileDialog.OpenFile
        nameFilters: [qsTr("Studio backup (*.json)")]
        onAccepted: settingsModel.openBackup(selectedFile)
    }
}
