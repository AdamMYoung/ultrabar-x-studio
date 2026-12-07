import QtQuick
import QtQuick.Layouts

Item {
    id: automate
    property string tab: "controls"
    signal navigate(string key)

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        RowLayout {
            Layout.leftMargin: 28
            Layout.rightMargin: 28
            Layout.topMargin: 24
            spacing: Theme.spacing
            UText { role: "title"; text: qsTr("Automate") }
            Item { Layout.fillWidth: true }
            Segmented {
                objectName: "automateTabs"
                current: automate.tab
                options: [{ "id": "controls", "label": qsTr("Keys and knobs") }, { "id": "run", "label": qsTr("Run an action") }]
                onPicked: id => automate.tab = id
            }
        }
        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: automate.tab === "run" ? 1 : 0
            BindingsPage { onNavigate: key => automate.navigate(key) }
            ActionsPage {}
        }
    }
}
