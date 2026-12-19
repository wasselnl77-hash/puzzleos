import QtQuick

// Preview stand-in for Kirigami.Icon: renders Breeze SVGs through the "theme" image provider (see run.py).
Item {
    id: root
    property string name
    property color tint: Style.text
    property bool mask: String(name).indexOf("symbolic") >= 0
    implicitWidth: 22
    implicitHeight: 22
    Image {
        anchors.fill: parent
        sourceSize: Qt.size(Math.max(1, root.width * 2), Math.max(1, root.height * 2))
        smooth: true
        source: {
            const n = String(root.name)
            if (n.indexOf("file:") === 0) return "image://theme/FILE|" + n.substring(7) + "|" + String(root.tint).replace("#", "")
            return n === "" ? "" : "image://theme/" + n + "|" + String(root.tint).replace("#", "")
        }
    }
}
