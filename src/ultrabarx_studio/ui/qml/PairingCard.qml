import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Pairing with a Core, and preparing its bar. Shown only for the paired connection.
ColumnLayout {
    id: card
    objectName: "pairingCard"
    visible: pairing.link === "paired" && (pairing.needed || studio.connected || pairing.message !== "")
    spacing: 10

    property bool confirming: false

    UText {
        Layout.fillWidth: true
        visible: pairing.needed
        wrapMode: Text.Wrap
        text: pairing.waitingForApproval
              ? qsTr("Approve UltraBar X Studio on the Core's screen now.")
              : qsTr("Pair once so the Core trusts Studio. You will be asked to approve it on the Core's screen.")
    }
    Button {
        objectName: "pairButton"
        visible: pairing.needed
        enabled: pairing.busy === ""
        highlighted: true
        text: qsTr("Pair")
        onClicked: pairing.pair()
    }

    Button {
        objectName: "setupButton"
        visible: studio.connected && !card.confirming
        enabled: pairing.busy === ""
        text: qsTr("Set up this bar…")
        onClicked: card.confirming = true
    }
    UText {
        objectName: "setupWarning"
        Layout.fillWidth: true
        visible: card.confirming
        wrapMode: Text.Wrap
        color: Theme.warn
        text: qsTr("This replaces the layouts and module list on your Core so that every key and knob reports to Studio. What is there now cannot be brought back. Only KnobKeys and DotKeys are kept. It takes about a minute, then the Core must be restarted.")
    }
    RowLayout {
        visible: card.confirming
        spacing: 10
        Button {
            objectName: "setupConfirm"
            highlighted: true
            text: qsTr("Replace and set up")
            onClicked: {
                card.confirming = false
                pairing.setUp()
            }
        }
        Button {
            objectName: "setupCancel"
            text: qsTr("Cancel")
            onClicked: card.confirming = false
        }
    }
    RowLayout {
        visible: pairing.busy !== ""
        spacing: 10
        StatusDot { pulsing: true; tone: Theme.accent }
        UText {
            role: "muted"
            text: pairing.settingUp ? qsTr("Looking for modules, about a minute…") : qsTr("Waiting for approval…")
        }
    }
    UText {
        objectName: "pairingMessage"
        Layout.fillWidth: true
        visible: pairing.message !== ""
        wrapMode: Text.Wrap
        color: pairing.failed ? Theme.danger : Theme.text
        text: pairing.message
    }
    UText {
        Layout.fillWidth: true
        visible: studio.connected
        role: "muted"
        wrapMode: Text.Wrap
        text: qsTr("Over this connection the Core does not say which knob turned, so turning any KnobKey counts as the first one.")
    }
}
