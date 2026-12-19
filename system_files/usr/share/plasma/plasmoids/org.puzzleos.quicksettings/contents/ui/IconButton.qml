import QtQuick

// Round flat icon button with a hover/press colour transition.
Item {
    id: root
    property string iconName
    property int iconSize: 18
    property bool checked: false
    property string tip
    signal clicked()

    readonly property bool hovered: hover.hovered
    readonly property bool pressed: tap.pressed

    implicitWidth: 36
    implicitHeight: 36
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: tip
    Accessible.onPressAction: clicked()
    Keys.onSpacePressed: clicked()
    Keys.onReturnPressed: clicked()

    scale: pressed ? 0.92 : 1
    Behavior on scale { NumberAnimation { duration: Style.pressDuration; easing.type: Easing.OutCubic } }

    Rectangle {
        anchors.fill: parent
        radius: width / 2
        color: root.checked ? Style.accent : root.pressed ? Style.cardPress : root.hovered ? Style.cardHover : Style.clear
        Behavior on color { ColorAnimation { duration: Style.hoverDuration } }
        border.width: root.activeFocus ? 2 : 0
        border.color: Style.text
    }
    QsIcon {
        anchors.centerIn: parent
        width: root.iconSize
        height: root.iconSize
        name: root.iconName
        tint: root.checked ? Style.accentText : Style.text
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { id: tap; onTapped: root.clicked() }
}
