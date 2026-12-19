pragma ComponentBehavior: Bound

import QtQuick

// Segmented control. The highlight slides with a transform (x translate), never a layout change.
Item {
    id: root
    // [{ key, label }]
    property var options: []
    property string current
    signal picked(string key)

    implicitHeight: 34
    readonly property int currentIndex: {
        for (let i = 0; i < options.length; i++)
            if (options[i].key === current) return i
        return -1
    }
    readonly property real segW: options.length > 0 ? width / options.length : width

    Rectangle {
        anchors.fill: parent
        radius: height / 2
        color: Style.card
    }
    Rectangle {
        id: highlight
        visible: root.currentIndex >= 0
        width: root.segW
        height: parent.height
        radius: height / 2
        color: Style.accent
        transform: Translate {
            x: Math.max(0, root.currentIndex) * root.segW
            Behavior on x { NumberAnimation { duration: Style.knobDuration; easing.type: Easing.OutCubic } }
        }
    }
    Row {
        anchors.fill: parent
        Repeater {
            model: root.options
            delegate: Item {
                id: seg
                required property var modelData
                required property int index
                width: root.segW
                height: root.height
                activeFocusOnTab: true
                Keys.onSpacePressed: root.picked(seg.modelData.key)
                Accessible.role: Accessible.RadioButton
                Accessible.name: seg.modelData.label
                Accessible.checked: root.currentIndex === index
                Rectangle {
                    anchors.fill: parent
                    radius: height / 2
                    color: segHover.hovered && root.currentIndex !== seg.index ? Style.cardHover : Style.clear
                    Behavior on color { ColorAnimation { duration: Style.hoverDuration } }
                    border.width: seg.activeFocus ? 2 : 0
                    border.color: Style.text
                }
                Text {
                    anchors.centerIn: parent
                    width: parent.width - 8
                    horizontalAlignment: Text.AlignHCenter
                    elide: Text.ElideRight
                    text: seg.modelData.label
                    font.pixelSize: 12
                    font.weight: root.currentIndex === seg.index ? Font.DemiBold : Font.Normal
                    color: root.currentIndex === seg.index ? Style.accentText : Style.text
                    renderType: Text.NativeRendering
                }
                HoverHandler { id: segHover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: root.picked(seg.modelData.key) }
            }
        }
    }
}
