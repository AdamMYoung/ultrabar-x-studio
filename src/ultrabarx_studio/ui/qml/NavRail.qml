import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Shapes

Rectangle {
    id: rail
    property int current: 0
    property var titles: []
    property var keys: []
    signal picked(int index)

    // 24x24 line icons from the design canvas.
    readonly property var icons: ({
        "bar": "M3 9h18v6H3z M7 12h4",
        "scenes": "M12 3l9 5-9 5-9-5 9-5z M3 13l9 5 9-5",
        "automate": "M13 2L4 14h7l-1 8 9-12h-7l1-8z",
        "integrations": "M9 2v5M15 2v5M6 7h12v4a6 6 0 0 1-12 0V7zM12 17v5",
        "library": "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
        "monitor": "M3 12h4l3-8 4 16 3-8h4",
        "device": "M7 7h10v10H7z M10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4",
        "settings": "M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M14 4v4M8 10v4M16 16v4"
    })

    color: "transparent"

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 8
        anchors.topMargin: 16
        spacing: 4

        // The app mark.
        Item {
            Layout.alignment: Qt.AlignHCenter
            Layout.bottomMargin: 14
            implicitWidth: 34
            implicitHeight: 18
            Rectangle { anchors.fill: parent; radius: 5; color: "#c9ccd2" }
            Rectangle { x: 4; y: 4; width: 15; height: 10; radius: 2; color: Theme.background }
            Rectangle { x: 23; y: 5; width: 8; height: 8; radius: 4; color: Theme.accent }
        }

        Repeater {
            model: rail.titles
            delegate: Button {
                id: item
                required property int index
                required property string modelData
                objectName: "nav_" + rail.keys[index]
                readonly property bool selected: rail.current === index
                Layout.fillWidth: true
                Layout.preferredHeight: 58
                leftPadding: 2
                rightPadding: 2
                flat: true
                checked: selected
                Accessible.name: modelData
                onClicked: rail.picked(index)
                contentItem: ColumnLayout {
                    spacing: 5
                    Shape {
                        Layout.alignment: Qt.AlignHCenter
                        implicitWidth: 22
                        implicitHeight: 22
                        preferredRendererType: Shape.CurveRenderer
                        ShapePath {
                            scale: Qt.size(22 / 24, 22 / 24)
                            strokeColor: item.selected ? Theme.accent : Theme.textMuted
                            strokeWidth: 1.7
                            fillColor: "transparent"
                            capStyle: ShapePath.RoundCap
                            joinStyle: ShapePath.RoundJoin
                            PathSvg { path: rail.icons[rail.keys[item.index]] }
                        }
                    }
                    Text {
                        Layout.fillWidth: true
                        text: item.modelData
                        textFormat: Text.PlainText
                        color: item.selected ? Theme.text : Theme.textMuted
                        font.family: Theme.fontFamily
                        font.pixelSize: 11
                        font.variableAxes: ({ "wght": 500 })
                        horizontalAlignment: Text.AlignHCenter
                        elide: Text.ElideRight
                    }
                }
                background: Rectangle {
                    radius: 12
                    color: item.selected ? Theme.surfaceRaised : item.hovered ? Theme.surface : "transparent"
                    border.width: item.visualFocus ? 2 : 0
                    border.color: Theme.accent
                    Behavior on color { ColorAnimation { duration: Theme.animationMs } }
                }
            }
        }
        Item { Layout.fillHeight: true }
    }
}
