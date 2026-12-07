import QtQuick

// A coloured dot with an expanding ring while something is live.
Item {
    id: dot
    property color tone: Theme.ok
    property bool pulsing: false
    implicitWidth: 8
    implicitHeight: 8

    Rectangle {
        anchors.fill: parent
        radius: width / 2
        color: dot.tone
        Behavior on color { ColorAnimation { duration: Theme.animationMs } }
    }
    Rectangle {
        id: ring
        objectName: "pulseRing"
        anchors.fill: parent
        radius: width / 2
        color: dot.tone
        visible: dot.pulsing && !Theme.reduceMotion
        ParallelAnimation {
            running: ring.visible
            loops: Animation.Infinite
            NumberAnimation { target: ring; property: "scale"; from: 1; to: 2.8; duration: Theme.pulseMs }
            NumberAnimation { target: ring; property: "opacity"; from: 0.8; to: 0; duration: Theme.pulseMs }
        }
    }
}
