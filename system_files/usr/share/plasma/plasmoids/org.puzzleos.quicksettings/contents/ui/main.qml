import QtQuick
import QtQuick.Layouts

import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.kirigami as Kirigami

// PuzzleOS Quick Settings: a chevron button at the top of the left panel and a popup to its right.
//
// Why a PlasmaCore.AppletPopup of our own instead of the stock fullRepresentation popup:
//  * it is the same window class Plasma uses for applet popups (libplasma 6.8.4 src/plasmaquick/appletpopup.cpp:
//    Qt::Dialog + plasma-shell role "appletpopup"), and the System Tray applet creates one from QML the same way
//    (plasma-workspace 6.8.4 applets/systemtray/qml/main.qml);
//  * it exposes `animated` (popupplasmawindow.h). With animated=true KWin's sliding-popups effect slides and fades the
//    whole window; with false nothing animates the window and we do it inside the content. Exactly one animation plays;
//  * it is created once and the QML tree under it is built once, never re-created on open.
PlasmoidItem {
    id: root

    preferredRepresentation: compactRepresentation
    // A PlasmoidItem only instantiates its compactRepresentation when it also has a fullRepresentation (otherwise the
    // panel slot stays empty and gets no events). The real content lives in our own popup, so this is a stub that is
    // never shown (activationTogglesExpanded is false and nothing sets expanded).
    fullRepresentation: Item {}
    activationTogglesExpanded: false
    Plasmoid.status: PlasmaCore.Types.ActiveStatus
    toolTipMainText: Style.t("Quick Settings")
    toolTipSubText: ""

    // ------------------------------------------------------------------ settings
    readonly property bool hoverMode: Plasmoid.configuration.openOnHover
    readonly property bool ownAnim: Plasmoid.configuration.ownAnimation

    // ------------------------------------------------------------------ open/close state
    readonly property bool wantOpen: driver.wantOpen
    readonly property bool openedByHover: driver.openedByHover
    function open(byHover) { driver.open(byHover) }
    function close() { driver.close() }
    function toggle(wasOpen) { driver.toggle(wasOpen) }

    PopupDriver {
        id: driver
        content: content
        win: popup
        ownAnimation: root.ownAnim
    }

    Connections {
        target: Plasmoid
        function onActivated() { root.toggle(root.wantOpen) }   // global shortcut "Activate Quick Settings"
    }

    // ------------------------------------------------------------------ hover open/close
    readonly property bool pointerInside: compactItemHovered || content.hovered
    property bool compactItemHovered: false

    function evaluateHover() {
        if (!hoverMode) {
            hoverOpenTimer.stop()
            hoverCloseTimer.stop()
            return
        }
        if (pointerInside) {
            hoverCloseTimer.stop()
            if (!wantOpen) hoverOpenTimer.restart()
        } else {
            hoverOpenTimer.stop()
            if (wantOpen && openedByHover) hoverCloseTimer.restart()
        }
    }
    onPointerInsideChanged: evaluateHover()
    onHoverModeChanged: evaluateHover()
    Timer { id: hoverOpenTimer; interval: Style.hoverOpenDelay; onTriggered: if (root.pointerInside && !root.wantOpen) root.open(true) }
    Timer { id: hoverCloseTimer; interval: Style.hoverCloseDelay; onTriggered: if (!root.pointerInside && root.wantOpen && root.openedByHover) root.close() }

    // ------------------------------------------------------------------ backends (each may fail to load)
    // A missing QML module or a missing service only hides the matching card/tile.
    Item {
        visible: false
        component Backend: Loader {
            asynchronous: false
            onStatusChanged: if (status === Loader.Error) console.warn("[quicksettings] backend not available:", source)
        }
        Backend { id: volumeL; source: "backends/VolumeBackend.qml" }
        Backend { id: brightL; source: "backends/BrightnessBackend.qml" }
        Backend { id: batteryL; source: "backends/BatteryBackend.qml" }
        Backend { id: profileL; source: "backends/PowerProfileBackend.qml" }
        Backend { id: networkL; source: "backends/NetworkBackend.qml" }
        Backend { id: btL; source: "backends/BluetoothBackend.qml" }
        Backend { id: nightL; source: "backends/NightLightBackend.qml" }
        Backend { id: dndL; source: "backends/DndBackend.qml" }
        Backend { id: awakeL; source: "backends/KeepAwakeBackend.qml" }
        Backend { id: mediaL; source: "backends/MediaBackend.qml" }
        Backend { id: notifL; source: "backends/NotifBackend.qml" }
        Backend { id: launcherL; source: "backends/LauncherBackend.qml" }
    }

    // ------------------------------------------------------------------ the popup (built once, kept alive)
    PlasmaCore.AppletPopup {
        id: popup
        visible: false
        visualParent: root.compactRepresentationItem
        popupDirection: switch (Plasmoid.location) {
            case PlasmaCore.Types.TopEdge: return Qt.BottomEdge
            case PlasmaCore.Types.LeftEdge: return Qt.RightEdge
            case PlasmaCore.Types.RightEdge: return Qt.LeftEdge
            default: return Qt.TopEdge
        }
        margin: 0
        animated: !root.ownAnim
        hideOnWindowDeactivate: true
        removeBorderStrategy: PlasmaCore.AppletPopup.AtScreenEdges | PlasmaCore.AppletPopup.AtPanelEdges
        backgroundHints: PlasmaCore.AppletPopup.SolidBackground   // opaque like the panel (the standard one is see-through without blur)

        // Closed from outside (focus moved away) or by close(): leave a clean state.
        onVisibleChanged: if (!visible) driver.windowHidden()

        mainItem: QsContent {
            id: content
            focus: true
            vol: volumeL.item
            bright: brightL.item
            bat: batteryL.item
            ppd: profileL.item
            net: networkL.item
            bt: btL.item
            nl: nightL.item
            dnd: dndL.item
            awake: awakeL.item
            media: mediaL.item
            notif: notifL.item
            launcher: launcherL.item
            ownAnimation: root.ownAnim
            animating: driver.animating
            onCloseRequested: root.close()

            ThemeBridge {}
        }
    }

    // ------------------------------------------------------------------ the panel button
    compactRepresentation: Item {
        id: compact

        readonly property bool hovered: hover.hovered
        property bool wasOpen: false

        Layout.minimumWidth: Kirigami.Units.iconSizes.small
        Layout.minimumHeight: Kirigami.Units.iconSizes.small
        Layout.preferredHeight: Math.max(Kirigami.Units.iconSizes.medium + Kirigami.Units.smallSpacing * 2, 36)
        Layout.fillWidth: true

        onHoveredChanged: root.compactItemHovered = hovered
        Component.onDestruction: root.compactItemHovered = false

        Accessible.role: Accessible.Button
        Accessible.name: Style.t("Quick Settings")
        Accessible.onPressAction: root.toggle(root.wantOpen)
        activeFocusOnTab: true
        Keys.onSpacePressed: root.toggle(root.wantOpen)
        Keys.onReturnPressed: root.toggle(root.wantOpen)

        Rectangle {
            anchors.centerIn: parent
            width: Math.min(parent.width, parent.height) - 8
            height: width
            radius: Style.radius - 4
            color: tap.pressed ? Style.cardPress : (compact.hovered || root.wantOpen) ? Style.cardHover : Style.clear
            Behavior on color { ColorAnimation { duration: Style.hoverDuration } }
        }

        // Chevron points to the popup; turns around while it is open (rotation is a GPU transform).
        Kirigami.Icon {
            id: glyph
            anchors.centerIn: parent
            width: Kirigami.Units.iconSizes.smallMedium
            height: width
            source: Qt.resolvedUrl("../images/chevron.svg")
            isMask: true
            color: Kirigami.Theme.textColor
            rotation: root.wantOpen ? 180 : 0
            Behavior on rotation { NumberAnimation { duration: Style.knobDuration; easing.type: Easing.OutCubic } }
        }

        HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
        TapHandler {
            id: tap
            // Remember the state at press time: pressing the panel may already have closed the popup.
            onPressedChanged: if (pressed) compact.wasOpen = root.wantOpen
            onTapped: root.toggle(compact.wasOpen)
        }
    }
}
