import QtQuick

// Rounded toggle tile: icon, label, state line. Only colour and scale animate (no relayout).
Item {
    id: root

    property string iconName
    property string label
    property string subtitle
    property bool active: false
    signal clicked()
    signal secondaryClicked()

    readonly property bool hovered: hover.hovered
    readonly property bool pressed: tap.pressed

    implicitHeight: 60
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: label + (subtitle ? ", " + subtitle : "")
    Accessible.checkable: true
    Accessible.checked: active
    Accessible.onPressAction: clicked()

    Keys.onSpacePressed: clicked()
    Keys.onReturnPressed: clicked()

    scale: pressed ? 0.97 : 1
    Behavior on scale { NumberAnimation { duration: Style.pressDuration; easing.type: Easing.OutCubic } }

    Rectangle {
        id: bg
        anchors.fill: parent
        radius: Style.radius
        color: root.active
            ? (root.pressed ? Qt.darker(Style.accent, 1.15) : root.hovered ? Qt.lighter(Style.accent, 1.12) : Style.accent)
            : (root.pressed ? Style.cardPress : root.hovered ? Style.cardHover : Style.card)
        Behavior on color { ColorAnimation { duration: Style.hoverDuration } }
        border.width: root.activeFocus ? 2 : 0
        border.color: Style.text
    }

    Rectangle {
        id: badge
        x: 12
        anchors.verticalCenter: parent.verticalCenter
        width: 34
        height: 34
        radius: 17
        color: root.active ? Qt.rgba(1, 1, 1, 0.22) : Qt.rgba(Style.text.r, Style.text.g, Style.text.b, 0.10)
        Behavior on color { ColorAnimation { duration: Style.hoverDuration } }
        QsIcon {
            anchors.centerIn: parent
            width: 20
            height: 20
            name: root.iconName
            tint: root.active ? Style.accentText : Style.text
        }
    }

    Column {
        anchors {
            left: badge.right
            leftMargin: 10
            right: parent.right
            rightMargin: 10
            verticalCenter: parent.verticalCenter
        }
        spacing: 1
        Text {
            width: parent.width
            text: root.label
            elide: Text.ElideRight
            color: root.active ? Style.accentText : Style.text
            font.pixelSize: 13
            font.weight: Font.DemiBold
            renderType: Text.NativeRendering
        }
        Text {
            width: parent.width
            visible: text.length > 0
            text: root.subtitle
            elide: Text.ElideRight
            color: root.active ? Qt.rgba(1, 1, 1, 0.82) : Style.dim
            font.pixelSize: 11
            renderType: Text.NativeRendering
        }
    }

    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler {
        id: tap
        acceptedButtons: Qt.LeftButton
        onTapped: root.clicked()
        onLongPressed: root.secondaryClicked()
    }
    TapHandler {
        acceptedButtons: Qt.RightButton
        onTapped: root.secondaryClicked()
    }
}
