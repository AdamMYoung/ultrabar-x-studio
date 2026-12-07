import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        ColumnLayout {
            Layout.margins: 28
            Layout.bottomMargin: 0
            spacing: Theme.spacing
            UText { role: "title"; text: qsTr("Settings") }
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
        UpdatesPage {
            Layout.fillWidth: true
            Layout.fillHeight: true
        }
    }
}
