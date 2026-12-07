pragma Singleton
import QtQuick

// Design tokens shared by every page, taken from the interactive design canvas.
QtObject {
    property bool highContrast: false
    property bool reduceMotion: false

    // Surfaces, darkest first.
    readonly property color background: highContrast ? "#000000" : "#0b0c0f"
    readonly property color field: highContrast ? "#000000" : "#0e1014"
    readonly property color surface: highContrast ? "#000000" : "#13151a"
    readonly property color raised: highContrast ? "#101010" : "#171a20"
    readonly property color surfaceRaised: highContrast ? "#1a1a1a" : "#1d2028"
    readonly property color hover: highContrast ? "#262626" : "#1f232b"

    // Lines: dividers, card edges, control edges, hovered control edges.
    readonly property color divider: highContrast ? "#ffffff" : "#1d2028"
    readonly property color cardBorder: highContrast ? "#ffffff" : "#232730"
    readonly property color border: highContrast ? "#ffffff" : "#2b303a"
    readonly property color borderHover: highContrast ? "#ffd000" : "#3b4250"

    readonly property color text: highContrast ? "#ffffff" : "#eceef2"
    readonly property color textSoft: highContrast ? "#ffffff" : "#c3c9d4"
    readonly property color textMuted: highContrast ? "#e6e6e6" : "#98a1b0"
    readonly property color accent: highContrast ? "#ffd000" : "#ffb454"
    readonly property color accentInk: "#14100a"
    readonly property color ok: highContrast ? "#00ff9c" : "#5be3a1"
    readonly property color warn: highContrast ? "#ffd000" : "#ffcf8a"
    readonly property color warnSurface: highContrast ? "#000000" : "#2a2010"
    readonly property color warnBorder: highContrast ? "#ffd000" : "#6b4a1f"
    readonly property color danger: highContrast ? "#ff8080" : "#ff8c7a"

    readonly property string fontFamily: "Inter Tight"
    readonly property string monoFamily: "JetBrains Mono"
    readonly property int textSmall: 12
    readonly property int textBody: 14
    readonly property int textHeading: 17
    readonly property int textTitle: 30

    readonly property int radius: 10      // controls
    readonly property int cardRadius: 16
    readonly property int spacing: 16

    // Motion. Everything animated takes its duration from here, so one switch stops it all.
    readonly property int animationMs: reduceMotion ? 0 : 350
    readonly property int riseMs: reduceMotion ? 0 : 450
    readonly property int pulseMs: 2000
    readonly property list<real> easing: [0.2, 0.8, 0.2, 1.0, 1.0, 1.0]
}
