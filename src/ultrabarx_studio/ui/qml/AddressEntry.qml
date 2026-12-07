import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// For when a search finds nothing: type the Core's address.
RowLayout {
    objectName: "addressEntry"
    visible: !studio.demoDevice && !studio.connected
    spacing: 10
    TextField {
        id: address
        objectName: "addressField"
        Layout.fillWidth: true
        placeholderText: qsTr("Or enter the Core's address, like 192.168.1.20")
        Accessible.name: qsTr("Core address")
        onAccepted: studio.connectAddress(text)
    }
    Button {
        objectName: "addressButton"
        text: qsTr("Connect")
        enabled: address.text.trim() !== "" && !studio.connecting
        onClicked: studio.connectAddress(address.text)
    }
}
