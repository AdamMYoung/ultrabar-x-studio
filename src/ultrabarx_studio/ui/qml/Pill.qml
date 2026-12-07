import QtQuick

// A small status capsule. `tone`: neutral | accent | ok | warn.
Rectangle {
    id: pill
    property string text: ""
    property string tone: "neutral"
    implicitWidth: label.implicitWidth + 18
    implicitHeight: 21
    radius: height / 2
    color: tone === "accent" ? Theme.accent : Theme.surfaceRaised
    border.width: tone === "accent" ? 0 : 1
    border.color: Theme.border
    Text {
        id: label
        anchors.centerIn: parent
        text: pill.text
        textFormat: Text.PlainText
        font.family: Theme.fontFamily
        font.pixelSize: 11
        font.variableAxes: ({ "wght": 600 })
        color: pill.tone === "accent" ? Theme.accentInk : pill.tone === "ok" ? Theme.ok
               : pill.tone === "warn" ? Theme.warn : Theme.textSoft
    }
}
