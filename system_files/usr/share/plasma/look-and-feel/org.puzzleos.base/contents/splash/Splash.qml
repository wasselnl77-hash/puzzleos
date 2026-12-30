// SPDX-License-Identifier: Apache-2.0
// Asleep while the desktop loads, awake when it is there.
import QtQuick

Rectangle {
    id: root
    color: "black"
    property int stage
    readonly property bool awake: stage >= 5
    readonly property real unit: Math.min(width, height) / 100

    Item {
        id: piece
        anchors.centerIn: parent
        width: root.unit * 24
        height: width

        Image {
            anchors.fill: parent
            source: "images/closed.png"
            visible: !root.awake
            smooth: true
            mipmap: true
        }
        Image {
            anchors.fill: parent
            source: "images/open.png"
            visible: root.awake
            smooth: true
            mipmap: true
        }
        Repeater {
            model: 3
            Text {
                required property int index
                visible: !root.awake
                text: "z"
                color: "#faf0d6"
                font.bold: true
                font.pixelSize: root.unit * (3 + index)
                x: piece.width * (0.80 + index * 0.13)
                y: piece.height * (0.16 - index * 0.17)
                opacity: root.stage > index ? 1 : 0.15
            }
        }
    }
}
