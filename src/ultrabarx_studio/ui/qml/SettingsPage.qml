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
            UCard {
                Layout.fillWidth: true
                Layout.preferredHeight: appearance.implicitHeight + 36
                ColumnLayout {
                    id: appearance
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.margins: 18
                    spacing: 10
                    SectionLabel { text: qsTr("Appearance") }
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
            }
            UpdatesPage { Layout.fillWidth: true }
            Button { objectName: "runSetupAgain"; text: qsTr("Run setup again"); onClicked: studio.restartOnboarding() }
            Item { Layout.preferredHeight: 28 }
        }
    }
}
