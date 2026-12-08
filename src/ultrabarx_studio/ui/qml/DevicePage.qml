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
            width: Math.min(900, scroll.availableWidth - 56)
            spacing: Theme.spacing

            UText { role: "title"; text: qsTr("Device") }
            DemoNotice { Layout.fillWidth: true }
            AdbNotice { Layout.fillWidth: true }

            UCard {
                Layout.fillWidth: true
                Layout.preferredHeight: link.implicitHeight + 36
                ColumnLayout {
                    id: link
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.margins: 18
                    spacing: 12
                    RowLayout {
                        spacing: 10
                        StatusDot {
                            tone: studio.connecting || studio.reconnecting ? Theme.accent
                                  : studio.connected ? Theme.ok
                                  : studio.connectFailed ? Theme.danger : Theme.textMuted
                            pulsing: studio.connecting || studio.reconnecting
                        }
                        UText {
                            objectName: "statusText"
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            color: studio.connectFailed ? Theme.danger : Theme.text
                            text: studio.status
                        }
                        Button {
                            objectName: "connectButton"
                            highlighted: true
                            text: qsTr("Connect")
                            visible: !studio.connected
                            enabled: !studio.connecting
                            onClicked: studio.connectDevice()
                        }
                        Button {
                            objectName: "disconnectButton"
                            text: qsTr("Disconnect")
                            visible: studio.connected
                            onClicked: studio.disconnectDevice()
                        }
                    }
                    Repeater {
                        model: studio.connected || studio.demoDevice ? [] : studio.foundDevices
                        delegate: Button {
                            required property var modelData
                            Layout.fillWidth: true
                            enabled: !studio.connecting
                            text: qsTr("Connect to %1 (%2, %3)").arg(modelData.name).arg(modelData.serial).arg(modelData.address)
                            onClicked: studio.connectTo(modelData.serial)
                        }
                    }
                    AddressEntry { Layout.fillWidth: true }
                    PairingCard { Layout.fillWidth: true }
                    Repeater {
                        model: studio.deviceFacts
                        delegate: RowLayout {
                            required property var modelData
                            SectionLabel { text: modelData.label; Layout.preferredWidth: 100 }
                            UText { role: "mono"; text: modelData.value; Layout.fillWidth: true; elide: Text.ElideRight }
                        }
                    }
                }
            }

            CheckBox {
                objectName: "useAdb"
                visible: !studio.demoDevice
                text: qsTr("Connect over ADB instead (advanced)")
                checked: pairing.useAdb
                onToggled: pairing.setUseAdb(checked)
            }
            UText {
                Layout.fillWidth: true
                visible: !studio.demoDevice
                role: "muted"
                wrapMode: Text.Wrap
                text: pairing.switchPending
                      ? qsTr("Close Studio and open it again to switch.")
                      : qsTr("ADB tells the knobs apart, but leaves your Core open to anyone on your network.")
            }

            SectionLabel { text: qsTr("Modules") }
            UText {
                visible: studio.modules.length === 0
                role: "muted"
                text: studio.connected ? (studio.demoDevice ? qsTr("No modules are attached.") : qsTr("No modules recognised yet.")) : qsTr("Connect to see the modules.")
            }
            UText {
                objectName: "reattachHint"
                Layout.fillWidth: true
                visible: studio.connected && pairing.link === "adb"
                role: "muted"
                wrapMode: Text.Wrap
                text: qsTr("A module missing from this list? Wait a few seconds, then detach it and attach it again so Studio can recognise it.")
            }
            ListView {
                objectName: "moduleList"
                Layout.fillWidth: true
                Layout.preferredHeight: contentHeight
                interactive: false
                model: studio.modules
                spacing: 8
                delegate: UCard {
                    required property var modelData
                    width: ListView.view.width
                    height: 60
                    Accessible.name: (modelData.online ? qsTr("%1, online") : qsTr("%1, offline")).arg(modelData.name)
                    RowLayout {
                        anchors.fill: parent
                        anchors.margins: 16
                        spacing: 12
                        UText { text: modelData.name; Layout.fillWidth: true }
                        UText { role: "mono"; text: modelData.serial; color: Theme.textMuted }
                        UText { visible: modelData.firmware !== ""; role: "mono"; text: modelData.firmware }
                        Pill { tone: modelData.online ? "ok" : "warn"; text: modelData.online ? qsTr("Online") : qsTr("Offline") }
                    }
                }
            }
            Item { Layout.preferredHeight: 28 }
        }
    }
}
