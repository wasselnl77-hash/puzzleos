import QtQuick

// Preview harness: a fake 48 px panel + the real QsContent/PopupDriver wired to mock backends.
Item {
    id: root
    width: 48 + Style.popupWidth + 16 + 24
    height: 780
    property alias content: content
    property alias driver: driver
    property alias win: win
    property bool ownAnimation: false
    property var samples: []

    QtObject { id: win; property bool visible: false; function requestActivate() {} }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "#3a1f55" }
            GradientStop { position: 1; color: "#1c2640" }
        }
    }

    // --- stand-in for the panel (the real button is main.qml's compactRepresentation, Kirigami based)
    Rectangle {
        id: panel
        width: 48; height: parent.height
        color: "#232629"
        Rectangle {
            x: 4; y: 4; width: 40; height: 40
            radius: Style.radius - 4
            color: win.visible ? Style.cardHover : Style.clear
            QsIcon {
                anchors.centerIn: parent
                width: 16; height: 16
                name: Qt.resolvedUrl("images/chevron.svg")
                mask: true
                rotation: win.visible ? 180 : 0
            }
        }
        Column {
            y: 330; x: 8; spacing: 12
            Repeater { model: ["help-contents", "plasmadiscover", "utilities-system-monitor", "kitty"]
                QsIcon { name: modelData; width: 32; height: 32 } }
        }
        QsIcon { x: 12; y: parent.height - 150; width: 24; height: 24; name: "network-wireless-symbolic" }
        Text { x: 7; y: parent.height - 110; text: "12:34"; color: "#fcfcfc"; font.pixelSize: 13 }
        QsIcon { x: 8; y: parent.height - 44; width: 32; height: 32; name: "start-here" }
    }

    // --- popup window frame (AppletPopup draws this itself in Plasma)
    Rectangle {
        id: frame
        x: 48
        y: 0
        visible: win.visible
        width: content.width + 16
        height: content.height + 16
        color: "#31363b"
        border.color: "#1b1e20"
        QsContent {
            id: content
            x: 8; y: 8
            vol: volL.item; bright: brL.item; bat: batL.item; ppd: ppL.item; net: netL.item; bt: btL.item
            nl: nlL.item; dnd: dndL.item; awake: awL.item; media: medL.item; notif: ntL.item; launcher: lnL.item
            ownAnimation: root.ownAnimation
            animating: driver.animating
        }
    }

    PopupDriver { id: driver; content: content; win: win; ownAnimation: root.ownAnimation }

    Item {
        visible: false
        Loader { id: volL; source: "backends/VolumeBackend.qml" }
        Loader { id: brL; source: "backends/BrightnessBackend.qml" }
        Loader { id: batL; source: "backends/BatteryBackend.qml" }
        Loader { id: ppL; source: "backends/PowerProfileBackend.qml" }
        Loader { id: netL; source: "backends/NetworkBackend.qml" }
        Loader { id: btL; source: "backends/BluetoothBackend.qml" }
        Loader { id: nlL; source: "backends/NightLightBackend.qml" }
        Loader { id: dndL; source: "backends/DndBackend.qml" }
        Loader { id: awL; source: "backends/KeepAwakeBackend.qml" }
        Loader { id: medL; source: "backends/MediaBackend.qml" }
        Loader { id: ntL; source: "backends/NotifBackend.qml" }
        Loader { id: lnL; source: "backends/LauncherBackend.qml" }
    }

    // ---- helpers for run.py ----
    function find(item, name) {
        if (item.objectName === name) return item
        for (let i = 0; i < item.children.length; i++) {
            const r = find(item.children[i], name)
            if (r) return r
        }
        return null
    }
    function geometry(name) {
        const it = find(content, name)
        const p = it.mapToItem(root, 0, 0)
        return { x: p.x, y: p.y, w: it.width, h: it.height }
    }
    function backend(name) {
        return { vol: volL.item, bright: brL.item, bat: batL.item, pp: ppL.item, net: netL.item, bt: btL.item,
                 nl: nlL.item, dnd: dndL.item, awake: awL.item, media: medL.item, notif: ntL.item, launcher: lnL.item }[name]
    }
    function showSettled() {            // open without animation: final state
        content.reset()
        content.intro = 1
        content.containerP = 1
        win.visible = true
    }
    function startRecording() {
        samples = []
        rec.running = true
    }
    FrameAnimation {
        id: rec
        running: false
        onTriggered: {
            const tile = root.find(content, "tileWifi")
            const r = []
            for (let i = 0; i < 8; i++) r.push(Style.reveal(content.intro, i))
            root.samples.push({
                t: rec.elapsedTime * 1000,
                cardOpacity: content.cardItem.opacity,
                cardX: content.cardItem.transform.length ? content.cardItem.transform[0].x : 0,
                tileOpacity: tile ? tile.opacity : -1,
                tileY: tile && tile.transform.length ? tile.transform[0].y : 0,
                layer: content.cardItem.layer.enabled,
                visible: win.visible
            })
        }
    }
    function stopRecording() { rec.running = false }
    function setSpeed(v) { Style.speed = v }
    function snapshotNow() {
        const tile = find(content, "tileWifi")
        return { cardOpacity: content.cardItem.opacity, cardX: content.cardItem.transform[0].x, tileOpacity: tile.opacity,
                 tileY: tile.transform[0].y, layer: content.cardItem.layer.enabled, visible: win.visible, running: driver.animating }
    }
}
