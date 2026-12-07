import QtQuick
import QtQuick.Templates as T
import ".."

T.Switch {
    id: control
    implicitWidth: implicitContentWidth + leftPadding + rightPadding
    implicitHeight: 30
    spacing: 10
    hoverEnabled: true
    font.family: Theme.fontFamily
    font.pixelSize: 13

    indicator: Rectangle {
        implicitWidth: 44
        implicitHeight: 26
        x: control.leftPadding
        anchors.verticalCenter: parent.verticalCenter
        radius: height / 2
        color: control.checked ? Theme.accent : Theme.surfaceRaised
        border.width: control.visualFocus ? 2 : 0
        border.color: Theme.text
        Behavior on color { ColorAnimation { duration: Theme.animationMs } }
        Rectangle {
            x: control.checked ? parent.width - width - 3 : 3
            y: 3
            width: 20
            height: 20
            radius: 10
            color: "#ffffff"
            Behavior on x { NumberAnimation { duration: Theme.animationMs; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easing } }
        }
    }
    contentItem: Text {
        leftPadding: control.indicator.width + control.spacing
        text: control.text
        font: control.font
        color: Theme.text
        textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter
    }
}
