pragma Singleton
import QtQuick

// Design tokens shared by every page. Colours follow the interactive design canvas.
QtObject {
    readonly property color background: "#0b0c0f"
    readonly property color surface: "#13151a"
    readonly property color surfaceRaised: "#1d2028"
    readonly property color border: "#2b303a"
    readonly property color text: "#eceef2"
    readonly property color textMuted: "#98a1b0"
    readonly property color accent: "#ffb454"
    readonly property color ok: "#5be3a1"
    readonly property color warn: "#ffcf8a"
    readonly property int radius: 12
    readonly property int spacing: 16
    readonly property int animationMs: Qt.styleHints.reducedMotion ? 0 : 250
}
