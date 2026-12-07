pragma Singleton
import QtQuick

// Design tokens shared by every page. Colours follow the interactive design canvas.
QtObject {
    property bool highContrast: false
    readonly property color background: highContrast ? "#000000" : "#0b0c0f"
    readonly property color surface: highContrast ? "#000000" : "#13151a"
    readonly property color surfaceRaised: highContrast ? "#1a1a1a" : "#1d2028"
    readonly property color border: highContrast ? "#ffffff" : "#2b303a"
    readonly property color text: highContrast ? "#ffffff" : "#eceef2"
    readonly property color textMuted: highContrast ? "#e6e6e6" : "#98a1b0"
    readonly property color accent: highContrast ? "#ffd000" : "#ffb454"
    readonly property color ok: highContrast ? "#00ff9c" : "#5be3a1"
    readonly property color warn: highContrast ? "#ffd000" : "#ffcf8a"
    readonly property int radius: 12
    readonly property int spacing: 16
    readonly property int animationMs: Qt.styleHints.reducedMotion ? 0 : 250
}
