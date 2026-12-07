import QtQuick

// The small upper-case monospace caption above a group.
Text {
    color: Theme.textMuted
    font.family: Theme.monoFamily
    font.pixelSize: 11
    font.variableAxes: ({ "wght": 500 })
    font.capitalization: Font.AllUppercase
    font.letterSpacing: 1
    textFormat: Text.PlainText
}
