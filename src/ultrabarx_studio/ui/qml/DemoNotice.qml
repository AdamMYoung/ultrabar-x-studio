import QtQuick

// Says plainly that no real hardware is involved.
Rectangle {
    objectName: "demoNotice"
    visible: studio.demoDevice
    implicitHeight: message.implicitHeight + 20
    radius: Theme.radius
    color: Theme.warnSurface
    border.color: Theme.warnBorder
    UText {
        id: message
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        anchors.margins: 14
        wrapMode: Text.Wrap
        color: Theme.warn
        text: qsTr("Demo mode: the device you see is built in. Start Studio without --demo to use your bar.")
    }
}
