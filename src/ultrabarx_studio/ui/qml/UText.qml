import QtQuick

// Text in one of the design's type roles. The bundled fonts are variable fonts, so weight is
// set on the axis; Qt's font.weight alone would only fake it.
Text {
    property string role: "body" // body | muted | heading | title | mono
    readonly property int weightAxis: role === "title" || role === "heading" ? 600 : role === "mono" ? 500 : 400

    color: role === "muted" ? Theme.textMuted : role === "mono" ? Theme.textSoft : Theme.text
    font.family: role === "mono" ? Theme.monoFamily : Theme.fontFamily
    font.pixelSize: role === "title" ? Theme.textTitle : role === "heading" ? Theme.textHeading
                    : role === "mono" ? Theme.textSmall : Theme.textBody
    font.variableAxes: ({ "wght": weightAxis })
    font.letterSpacing: role === "title" ? -0.6 : 0
    textFormat: Text.PlainText
}
