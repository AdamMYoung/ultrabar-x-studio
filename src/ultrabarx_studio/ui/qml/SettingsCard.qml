import QtQuick
import QtQuick.Layouts

// A titled card whose height follows its rows.
UCard {
    id: card
    default property alias rows: column.data
    property string title: ""
    Layout.fillWidth: true
    implicitHeight: column.implicitHeight + 36
    Layout.preferredHeight: implicitHeight

    ColumnLayout {
        id: column
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 18
        spacing: 10
        SectionLabel { text: card.title }
    }
}
