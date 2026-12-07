import QtQuick

// Fades its content up into place. Call play() when it should enter.
Item {
    id: rise
    default property alias content: holder.data

    function play() {
        if (Theme.riseMs === 0) return
        animation.restart()
    }

    Item {
        id: holder
        width: rise.width
        height: rise.height
    }
    ParallelAnimation {
        id: animation
        NumberAnimation { target: holder; property: "opacity"; from: 0; to: 1; duration: Theme.riseMs; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easing }
        NumberAnimation { target: holder; property: "y"; from: 10; to: 0; duration: Theme.riseMs; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easing }
    }
}
