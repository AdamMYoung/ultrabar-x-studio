import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    ScrollView {
        id: scroll
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth

        ColumnLayout {
            x: 28
            y: 28
            width: Math.min(760, scroll.availableWidth - 56)
            spacing: Theme.spacing

            UText { role: "title"; text: qsTr("Settings") }
            SettingsCard {
                title: qsTr("General")
                Switch {
                    objectName: "startAtLogin"
                    text: qsTr("Start at login")
                    enabled: settingsModel.autostartSupported
                    checked: settingsModel.autostart
                    onToggled: settingsModel.setAutostart(checked)
                }
                UText {
                    visible: !settingsModel.autostartSupported
                    Layout.fillWidth: true
                    role: "muted"
                    wrapMode: Text.Wrap
                    text: qsTr("This kind of installation cannot add itself to your login items.")
                }
                Button { objectName: "runSetupAgain"; text: qsTr("Run setup again"); onClicked: studio.restartOnboarding() }
            }
            SettingsCard {
                title: qsTr("Appearance")
                Switch {
                    objectName: "highContrast"
                    text: qsTr("High contrast")
                    checked: studio.highContrast
                    onToggled: studio.setHighContrast(checked)
                }
                Switch {
                    objectName: "reduceMotion"
                    text: qsTr("Reduce motion")
                    checked: studio.reduceMotion
                    onToggled: studio.setReduceMotion(checked)
                }
            }
            UpdatesPage { Layout.fillWidth: true }
            BackupCard {}
            SettingsCard {
                title: qsTr("Diagnostics")
                UText {
                    Layout.fillWidth: true
                    role: "muted"
                    wrapMode: Text.Wrap
                    text: qsTr("For bug reports. Contains no passwords, addresses or file paths.")
                }
                UText { objectName: "diagnostics"; Layout.fillWidth: true; role: "mono"; wrapMode: Text.Wrap; text: settingsModel.diagnostics }
                Button { objectName: "copyDiagnostics"; text: qsTr("Copy"); onClicked: settingsModel.copyDiagnostics() }
            }
            Item { Layout.preferredHeight: 28 }
        }
    }
}
