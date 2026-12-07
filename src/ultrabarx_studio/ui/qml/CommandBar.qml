import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: bar
    objectName: "commandBar"
    signal chosen(string kind, string id)
    modal: true
    focus: true
    width: 520
    height: 360
    anchors.centerIn: Overlay.overlay
    padding: 12
    background: Rectangle { radius: Theme.cardRadius; color: Theme.raised; border.color: Theme.border }
    enter: Transition {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.animationMs }
        NumberAnimation { property: "scale"; from: 0.97; to: 1; duration: Theme.animationMs; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easing }
    }
    onOpened: { query.text = ""; query.forceActiveFocus() }

    ColumnLayout {
        anchors.fill: parent
        TextField {
            id: query
            objectName: "commandQuery"
            Layout.fillWidth: true
            placeholderText: qsTr("Type a page, scene or action")
            Accessible.name: qsTr("Command")
            Keys.onDownPressed: list.incrementCurrentIndex()
            Keys.onUpPressed: list.decrementCurrentIndex()
            Keys.onReturnPressed: list.pick()
        }
        ListView {
            id: list
            objectName: "commandList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            currentIndex: 0
            model: studio.commands.filter(c => c.title.toLowerCase().indexOf(query.text.toLowerCase()) >= 0)
            function pick() {
                if (currentIndex >= 0 && currentIndex < count) {
                    const c = model[currentIndex]
                    bar.close()
                    bar.chosen(c.kind, c.id)
                }
            }
            delegate: ItemDelegate {
                required property var modelData
                required property int index
                width: ListView.view.width
                text: modelData.title
                highlighted: ListView.isCurrentItem
                onClicked: { list.currentIndex = index; list.pick() }
            }
        }
    }
}
