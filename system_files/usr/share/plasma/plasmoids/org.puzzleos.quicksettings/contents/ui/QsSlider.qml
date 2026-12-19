import QtQuick

// Pill slider with the icon inside the left end (tap the icon = mute, drag anywhere else = value).
//  - The fill follows the pointer 1:1 with no animation in the way.
//  - Writes to the backend are coalesced to at most one per rendered frame (FrameAnimation).
//  - Echoes of our own writes are ignored while dragging and for a short moment after release.
Item {
    id: root

    property real value: 0              // backend value, 0..1
    property string iconName
    property bool muted: false
    property string tip
    signal valueRequested(real v)       // at most once per frame
    signal iconClicked()

    readonly property bool dragging: area.pressed && !area.iconPress
    property real localValue: 0
    property bool holding: false         // keep local value briefly after release

    readonly property real shown: (dragging || holding) ? localValue : value
    // Animated only for outside changes (hardware keys etc.), never while the user drags.
    property real vis: shown
    Behavior on vis {
        enabled: !root.dragging && !root.holding
        NumberAnimation { duration: Math.round(140 * Style.speed); easing.type: Easing.OutCubic }
    }

    implicitHeight: 46
    activeFocusOnTab: true
    Accessible.role: Accessible.Slider
    Accessible.name: tip
    Accessible.description: Math.round(shown * 100) + " %"
    Keys.onLeftPressed: step(-0.05)
    Keys.onRightPressed: step(0.05)
    Keys.onSpacePressed: iconClicked()

    function step(d) {
        localValue = Math.max(0, Math.min(1, shown + d))
        request(localValue)
        holding = true
        holdTimer.restart()
    }

    property real pending: 0
    property bool dirty: false
    function request(v) {
        pending = v
        dirty = true
        flush.running = true
    }
    FrameAnimation {
        id: flush
        running: false
        onTriggered: {
            running = false
            if (root.dirty) {
                root.dirty = false
                root.valueRequested(root.pending)
            }
        }
    }
    Timer { id: holdTimer; interval: 450; onTriggered: root.holding = false }

    Rectangle {
        id: track
        anchors.fill: parent
        radius: height / 2
        color: Style.card
        border.width: root.activeFocus ? 2 : 0
        border.color: Style.text
    }

    Rectangle {
        id: fill
        height: parent.height
        width: height + root.vis * (parent.width - height)
        radius: height / 2
        color: root.muted ? Qt.rgba(Style.text.r, Style.text.g, Style.text.b, 0.30) : Style.accent
        Behavior on color { ColorAnimation { duration: Style.hoverDuration } }
    }

    QsIcon {
        x: (root.height - width) / 2
        anchors.verticalCenter: parent.verticalCenter
        width: 22
        height: 22
        name: root.iconName
        tint: root.muted ? Style.text : Style.accentText
    }

    Text {
        anchors {
            right: parent.right
            rightMargin: 16
            verticalCenter: parent.verticalCenter
        }
        text: Math.round(root.vis * 100) + " %"
        font.pixelSize: 12
        font.weight: Font.DemiBold
        color: root.vis > 0.84 && !root.muted ? Style.accentText : Style.dim
        opacity: root.muted ? 0.7 : 1
        renderType: Text.NativeRendering
    }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        preventStealing: true
        property bool iconPress: false
        property real startX: 0

        function setFrom(x) {
            const w = Math.max(1, root.width - root.height)
            root.localValue = Math.max(0, Math.min(1, (x - root.height) / w))
            root.request(root.localValue)
        }
        onPressed: mouse => {
            startX = mouse.x
            holdTimer.stop()
            iconPress = mouse.x < root.height
            if (!iconPress) {
                root.holding = true
                setFrom(mouse.x)
            }
        }
        onPositionChanged: mouse => {
            if (!pressed) return
            if (iconPress && Math.abs(mouse.x - startX) > 6) {
                iconPress = false
                root.holding = true
            }
            if (!iconPress) setFrom(mouse.x)
        }
        onReleased: mouse => {
            if (iconPress && Math.abs(mouse.x - startX) <= 6) root.iconClicked()
            iconPress = false
            if (root.holding) holdTimer.restart()
        }
        onCanceled: { iconPress = false; holdTimer.restart() }
    }
}
