import QtQuick

// What the real link needs, and the risk that comes with it.
Rectangle {
    objectName: "adbNotice"
    visible: pairing.link === "adb"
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
        text: qsTr("Studio listens to your bar over ADB over Wi-Fi, which must be switched on in the Core's developer options. While it is on, anyone on your network can take full control of the Core: use it only on a network you trust, and switch it off when you do not need it.")
    }
}
