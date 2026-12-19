pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts

// The popup's visual layer. It knows nothing about KDE modules: every backend arrives as an optional
// object (null when its module is missing or the hardware is absent) and its card/tile simply hides.
FocusScope {
    id: root

    // ---- backends (loaded items or null) ----
    property var vol: null
    property var bright: null
    property var bat: null
    property var ppd: null
    property var net: null
    property var bt: null
    property var nl: null
    property var dnd: null
    property var awake: null
    property var media: null
    property var notif: null
    property var launcher: null

    // ---- animation inputs, driven by main.qml ----
    property real intro: 1            // linear 0..1 over the whole staggered intro
    property real containerP: 1       // 0..1 eased open/close progress of the whole card (own animation mode)
    property bool ownAnimation: false
    property bool animating: false    // true only while an animation runs (enables the GPU layer)

    signal closeRequested()
    readonly property bool hovered: hover.hovered
    property alias cardItem: card      // for the preview harness (reads opacity/transform per frame)

    // 0 = main, 1 = outputs, 2 = notifications
    property int page: 0
    function reset() { page = 0 }

    // ---- derived state ----
    readonly property bool hasVol: !!vol && vol.available
    readonly property bool hasBright: !!bright && bright.available
    readonly property bool hasBat: !!bat && bat.available
    readonly property bool hasPpd: !!ppd && ppd.available
    readonly property bool hasMedia: !!media && media.available
    readonly property bool hasNotif: !!notif && notif.available
    readonly property var devices: hasVol ? vol.devices : []
    readonly property string defaultKey: {
        for (let i = 0; i < devices.length; i++) if (devices[i].isDefault) return devices[i].key
        return ""
    }

    function rowReveal(row) { return Style.reveal(root.intro, row) }
    readonly property real slide: ownAnimation ? 8 : 4

    function minutesText(m) {
        const h = Math.floor(m / 60)
        const mi = Math.round(m % 60)
        return h > 0 ? Style.t("%1 h %2 min", h, mi) : Style.t("%1 min", mi)
    }
    function batteryLine() {
        if (!hasBat) return ""
        const rem = bat.remainingMinutes
        switch (bat.chargeState) {
        case "charging": return rem > 0 ? Style.t("Charging, %1 until full", minutesText(rem)) : Style.t("Charging")
        case "discharging": return rem > 0 ? Style.t("%1 left", minutesText(rem)) : Style.t("On battery")
        case "full": return Style.t("Fully charged")
        default: return bat.pluggedIn ? Style.t("Plugged in") : Style.t("Not charging")
        }
    }
    function profileOptions() {
        const out = []
        const have = hasPpd ? ppd.profiles : []
        const names = { "power-saver": Style.t("Saver"), "balanced": Style.t("Balanced"), "performance": Style.t("Performance") }
        for (const k of ["power-saver", "balanced", "performance"]) if (have.indexOf(k) >= 0) out.push({ key: k, label: names[k] })
        return out
    }
    function openKcm(name) { if (launcher) launcher.open(name) }

    implicitWidth: Style.popupWidth
    implicitHeight: mainCol.implicitHeight + 2 * Style.margin   // no 380 px floor: it left empty space under short content
    Layout.minimumWidth: implicitWidth
    Layout.maximumWidth: implicitWidth
    Layout.preferredWidth: implicitWidth
    Layout.minimumHeight: implicitHeight
    Layout.maximumHeight: implicitHeight
    Layout.preferredHeight: implicitHeight

    Keys.onEscapePressed: event => {
        if (page !== 0) page = 0
        else closeRequested()
        event.accepted = true
    }

    HoverHandler { id: hover }

    // The animated container. layer.enabled only while an animation runs: one texture for the fade,
    // no per-item blending, and no texture memory when idle.
    Item {
        id: card
        anchors.fill: parent
        opacity: root.ownAnimation ? root.containerP : 1
        layer.enabled: root.animating
        layer.smooth: true
        transform: Translate { x: root.ownAnimation ? (1 - root.containerP) * -16 : 0 }

        // ================= main page =================
        property real subT: Math.max(outputsT, notifT)
        property real outputsT: root.page === 1 ? 1 : 0
        property real notifT: root.page === 2 ? 1 : 0
        Behavior on outputsT { NumberAnimation { duration: Style.pageDuration; easing.type: Easing.OutCubic } }
        Behavior on notifT { NumberAnimation { duration: Style.pageDuration; easing.type: Easing.OutCubic } }

        Item {
            id: mainPage
            anchors.fill: parent
            visible: card.subT < 1
            opacity: 1 - card.subT
            transform: Translate { x: -card.subT * 24 }

            ColumnLayout {
                id: mainCol
                anchors {
                    left: parent.left
                    right: parent.right
                    top: parent.top
                    margins: Style.margin
                }
                spacing: Style.gap

                // ---- volume + output choice ----
                ColumnLayout {
                    Layout.fillWidth: true
                    visible: root.hasVol
                    spacing: 6
                    opacity: root.rowReveal(0)
                    transform: Translate { y: (1 - root.rowReveal(0)) * root.slide }

                    QsSlider {
                        objectName: "sliderVolume"
                        Layout.fillWidth: true
                        value: root.hasVol ? root.vol.volume : 0
                        muted: root.hasVol && root.vol.muted
                        iconName: root.hasVol ? root.vol.iconName : "audio-volume-high-symbolic"
                        tip: Style.t("Volume")
                        onValueRequested: v => root.vol.setVolume(v)
                        onIconClicked: root.vol.toggleMute()
                    }

                    // Output devices: up to three as one-click chips, otherwise a button that opens the list.
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        visible: root.devices.length > 0

                        Segmented {
                            Layout.fillWidth: true
                            visible: root.devices.length >= 2 && root.devices.length <= 3
                            options: {
                                const o = []
                                for (const d of root.devices) o.push({ key: d.key, label: d.label })
                                return o
                            }
                            current: root.defaultKey
                            onPicked: key => root.vol.chooseDevice(key)
                        }
                        Item {
                            id: deviceName
                            Layout.fillWidth: true
                            visible: root.devices.length === 1 || root.devices.length > 3
                            implicitHeight: 34
                            Rectangle {
                                anchors.fill: parent
                                radius: height / 2
                                color: devTap.pressed ? Style.cardPress : devHover.hovered ? Style.cardHover : Style.card
                                Behavior on color { ColorAnimation { duration: Style.hoverDuration } }
                            }
                            QsIcon {
                                x: 12
                                anchors.verticalCenter: parent.verticalCenter
                                width: 16; height: 16
                                name: root.hasVol ? root.vol.deviceIcon : "audio-speakers-symbolic"
                            }
                            Text {
                                anchors { left: parent.left; leftMargin: 36; right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                                text: root.hasVol ? root.vol.deviceName : ""
                                elide: Text.ElideRight
                                color: Style.text
                                font.pixelSize: 12
                                renderType: Text.NativeRendering
                            }
                            HoverHandler { id: devHover; cursorShape: Qt.PointingHandCursor }
                            TapHandler { id: devTap; onTapped: root.page = 1 }
                        }
                        IconButton {
                            visible: root.devices.length >= 2
                            iconName: "application-menu-symbolic"
                            iconSize: 16
                            tip: Style.t("All outputs")
                            onClicked: root.page = 1
                        }
                    }
                }

                // ---- brightness ----
                QsSlider {
                    Layout.fillWidth: true
                    visible: root.hasBright
                    value: root.hasBright ? root.bright.value : 0
                    iconName: "brightness-high-symbolic"
                    tip: Style.t("Brightness")
                    onValueRequested: v => root.bright.setValue(v)
                    onIconClicked: {}
                    opacity: root.rowReveal(1)
                    transform: Translate { y: (1 - root.rowReveal(1)) * root.slide }
                }

                // ---- toggles ----
                GridLayout {
                    Layout.fillWidth: true
                    columns: 2
                    columnSpacing: Style.gap
                    rowSpacing: Style.gap
                    uniformCellWidths: true

                    Tile {
                        objectName: "tileWifi"
                        Layout.fillWidth: true
                        visible: !!root.net && root.net.available
                        iconName: root.net && root.net.wifiOn ? "network-wireless-symbolic" : "network-wireless-disconnected-symbolic"
                        label: Style.t("Wi-Fi")
                        subtitle: !root.net ? "" : root.net.airplaneOn ? Style.t("Airplane mode") : root.net.wifiOn ? (root.net.detail || Style.t("On")) : Style.t("Off")
                        active: !!root.net && root.net.wifiOn
                        opacity: root.rowReveal(2)
                        transform: Translate { y: (1 - root.rowReveal(2)) * root.slide }
                        onClicked: if (!root.net.airplaneOn) root.net.setWifi(!root.net.wifiOn)
                        onSecondaryClicked: root.openKcm("kcm_networkmanagement")
                    }
                    Tile {
                        Layout.fillWidth: true
                        visible: !!root.bt && root.bt.available
                        iconName: "network-bluetooth-symbolic"
                        label: Style.t("Bluetooth")
                        subtitle: !root.bt ? "" : root.bt.on ? (root.bt.detail || Style.t("On")) : Style.t("Off")
                        active: !!root.bt && root.bt.on
                        opacity: root.rowReveal(2)
                        transform: Translate { y: (1 - root.rowReveal(2)) * root.slide }
                        onClicked: root.bt.setOn(!root.bt.on)
                        onSecondaryClicked: root.openKcm("kcm_bluetooth")
                    }
                    Tile {
                        Layout.fillWidth: true
                        visible: !!root.nl && root.nl.available
                        iconName: "redshift-status-on-symbolic"
                        label: Style.t("Night Light")
                        subtitle: !root.nl ? "" : !root.nl.configured ? Style.t("Set up") : root.nl.on ? Style.t("On") : Style.t("Off")
                        active: !!root.nl && root.nl.on
                        opacity: root.rowReveal(3)
                        transform: Translate { y: (1 - root.rowReveal(3)) * root.slide }
                        onClicked: root.nl.configured ? (root.nl.togglable ? root.nl.toggle() : 0) : root.openKcm("kcm_nightlight")
                        onSecondaryClicked: root.openKcm("kcm_nightlight")
                    }
                    Tile {
                        Layout.fillWidth: true
                        visible: !!root.dnd && root.dnd.available
                        iconName: "notifications-disabled-symbolic"
                        label: Style.t("Do Not Disturb")
                        subtitle: !root.dnd ? "" : root.dnd.on ? Style.t("On") : Style.t("Off")
                        active: !!root.dnd && root.dnd.on
                        opacity: root.rowReveal(3)
                        transform: Translate { y: (1 - root.rowReveal(3)) * root.slide }
                        onClicked: root.dnd.set(!root.dnd.on)
                        onSecondaryClicked: root.openKcm("kcm_notifications")
                    }
                    Tile {
                        Layout.fillWidth: true
                        visible: !!root.net && root.net.airplaneAvailable
                        iconName: "flightmode-on"
                        label: Style.t("Airplane mode")
                        subtitle: !root.net ? "" : root.net.airplaneOn ? Style.t("On") : Style.t("Off")
                        active: !!root.net && root.net.airplaneOn
                        opacity: root.rowReveal(4)
                        transform: Translate { y: (1 - root.rowReveal(4)) * root.slide }
                        onClicked: root.net.setAirplane(!root.net.airplaneOn)
                    }
                    Tile {
                        Layout.fillWidth: true
                        visible: !!root.awake && root.awake.available
                        iconName: "system-suspend-inhibited"
                        label: Style.t("Keep awake")
                        subtitle: !root.awake ? "" : root.awake.on ? Style.t("On") : Style.t("Off")
                        active: !!root.awake && root.awake.on
                        opacity: root.rowReveal(4)
                        transform: Translate { y: (1 - root.rowReveal(4)) * root.slide }
                        onClicked: root.awake.set(!root.awake.on)
                        onSecondaryClicked: root.openKcm("kcm_powerdevilprofilesconfig")
                    }
                }

                // ---- battery + power profile ----
                Rectangle {
                    Layout.fillWidth: true
                    visible: root.hasBat || root.hasPpd
                    radius: Style.radius
                    color: Style.card
                    implicitHeight: batCol.implicitHeight + 24
                    opacity: root.rowReveal(5)
                    transform: Translate { y: (1 - root.rowReveal(5)) * root.slide }

                    ColumnLayout {
                        id: batCol
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                        spacing: 10

                        RowLayout {
                            Layout.fillWidth: true
                            visible: root.hasBat
                            spacing: 12
                            QsIcon {
                                name: root.hasBat ? root.bat.iconName : "battery-100-symbolic"
                                implicitWidth: 28; implicitHeight: 28
                                Layout.preferredWidth: 28; Layout.preferredHeight: 28
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 0
                                Text {
                                    text: root.hasBat ? root.bat.percent + " %" : ""
                                    color: Style.text
                                    font.pixelSize: 17
                                    font.weight: Font.DemiBold
                                    renderType: Text.NativeRendering
                                }
                                Text {
                                    Layout.fillWidth: true
                                    text: root.batteryLine()
                                    elide: Text.ElideRight
                                    color: Style.dim
                                    font.pixelSize: 12
                                    renderType: Text.NativeRendering
                                }
                            }
                        }
                        Text {
                            visible: !root.hasBat && root.hasPpd
                            text: Style.t("Power profile")
                            color: Style.text
                            font.pixelSize: 13
                            font.weight: Font.DemiBold
                            renderType: Text.NativeRendering
                        }
                        Segmented {
                            Layout.fillWidth: true
                            visible: root.hasPpd
                            options: root.profileOptions()
                            current: root.hasPpd ? root.ppd.activeProfile : ""
                            onPicked: key => root.ppd.setProfile(key)
                        }
                    }
                }

                // ---- media ----
                Rectangle {
                    Layout.fillWidth: true
                    visible: root.hasMedia
                    radius: Style.radius
                    color: Style.card
                    implicitHeight: 76
                    opacity: root.rowReveal(6)
                    transform: Translate { y: (1 - root.rowReveal(6)) * root.slide }

                    Rectangle {
                        id: art
                        x: 12
                        anchors.verticalCenter: parent.verticalCenter
                        width: 52; height: 52
                        radius: 8
                        color: Style.cardPress
                        Image {
                            anchors.fill: parent
                            source: root.hasMedia ? root.media.artUrl : ""
                            fillMode: Image.PreserveAspectCrop
                            asynchronous: true
                            sourceSize: Qt.size(104, 104)
                            visible: status === Image.Ready
                        }
                        QsIcon {
                            anchors.centerIn: parent
                            width: 24; height: 24
                            name: "multimedia-player-symbolic"
                            visible: !root.hasMedia || root.media.artUrl === ""
                        }
                    }
                    Column {
                        anchors { left: art.right; leftMargin: 12; right: ctl.left; rightMargin: 6; verticalCenter: parent.verticalCenter }
                        spacing: 1
                        Text {
                            width: parent.width
                            text: root.hasMedia ? root.media.track : ""
                            elide: Text.ElideRight
                            color: Style.text
                            font.pixelSize: 13
                            font.weight: Font.DemiBold
                            renderType: Text.NativeRendering
                        }
                        Text {
                            width: parent.width
                            text: root.hasMedia ? (root.media.artist || root.media.identity) : ""
                            elide: Text.ElideRight
                            color: Style.dim
                            font.pixelSize: 11
                            renderType: Text.NativeRendering
                        }
                    }
                    Row {
                        id: ctl
                        anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
                        spacing: 0
                        IconButton {
                            iconName: "media-skip-backward-symbolic"
                            tip: Style.t("Previous")
                            enabled: root.hasMedia && root.media.canPrevious
                            opacity: enabled ? 1 : 0.4
                            onClicked: root.media.previous()
                        }
                        IconButton {
                            iconName: root.hasMedia && root.media.playing ? "media-playback-pause-symbolic" : "media-playback-start-symbolic"
                            tip: root.hasMedia && root.media.playing ? Style.t("Pause") : Style.t("Play")
                            onClicked: root.media.playPause()
                        }
                        IconButton {
                            iconName: "media-skip-forward-symbolic"
                            tip: Style.t("Next")
                            enabled: root.hasMedia && root.media.canNext
                            opacity: enabled ? 1 : 0.4
                            onClicked: root.media.next()
                        }
                    }
                }

                // ---- footer: notifications + all settings ----
                RowLayout {
                    Layout.fillWidth: true
                    spacing: Style.gap
                    opacity: root.rowReveal(7)
                    transform: Translate { y: (1 - root.rowReveal(7)) * root.slide }

                    Item {
                        Layout.fillWidth: true
                        implicitHeight: 40
                        visible: root.hasNotif
                        activeFocusOnTab: true
                        Keys.onSpacePressed: root.page = 2
                        Keys.onReturnPressed: root.page = 2
                        Accessible.role: Accessible.Button
                        Accessible.name: Style.t("Notifications")
                        Rectangle {
                            anchors.fill: parent
                            radius: height / 2
                            color: nTap.pressed ? Style.cardPress : nHover.hovered ? Style.cardHover : Style.card
                            Behavior on color { ColorAnimation { duration: Style.hoverDuration } }
                            border.width: parent.activeFocus ? 2 : 0
                            border.color: Style.text
                        }
                        QsIcon {
                            x: 14
                            anchors.verticalCenter: parent.verticalCenter
                            width: 18; height: 18
                            name: "notifications-symbolic"
                        }
                        Text {
                            anchors { left: parent.left; leftMargin: 42; right: chev.left; rightMargin: 6; verticalCenter: parent.verticalCenter }
                            text: !root.hasNotif ? "" : root.notif.count === 0 ? Style.t("No notifications")
                                : root.notif.count === 1 ? Style.t("1 notification") : Style.t("%1 notifications", root.notif.count)
                            elide: Text.ElideRight
                            color: Style.text
                            font.pixelSize: 13
                            renderType: Text.NativeRendering
                        }
                        QsIcon {
                            id: chev
                            anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                            width: 14; height: 14
                            name: Qt.resolvedUrl("../images/chevron.svg")
                            mask: true
                            tint: Style.dim
                        }
                        HoverHandler { id: nHover; cursorShape: Qt.PointingHandCursor }
                        TapHandler { id: nTap; onTapped: root.page = 2 }
                    }
                    Item { Layout.fillWidth: true; visible: !root.hasNotif }
                    IconButton {
                        implicitWidth: 40
                        implicitHeight: 40
                        iconName: "configure-symbolic"
                        iconSize: 20
                        tip: Style.t("All settings")
                        onClicked: { root.openKcm(""); root.closeRequested() }
                    }
                }
            }
        }

        // ================= outputs page =================
        Item {
            id: outputsPage
            anchors.fill: parent
            visible: card.outputsT > 0
            opacity: card.outputsT
            transform: Translate { x: (1 - card.outputsT) * 24 }

            RowLayout {
                id: outHead
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: Style.margin }
                spacing: 6
                IconButton { iconName: "go-previous-symbolic"; tip: Style.t("Back"); onClicked: root.page = 0 }
                Text {
                    Layout.fillWidth: true
                    text: Style.t("Sound output")
                    color: Style.text
                    font.pixelSize: 15
                    font.weight: Font.DemiBold
                    renderType: Text.NativeRendering
                }
            }
            ListView {
                anchors { left: parent.left; right: parent.right; top: outHead.bottom; bottom: parent.bottom; margins: Style.margin; topMargin: 6 }
                clip: true
                spacing: 4
                model: root.devices
                boundsBehavior: Flickable.StopAtBounds
                delegate: Item {
                    id: dev
                    required property var modelData
                    width: ListView.view.width
                    height: 52
                    activeFocusOnTab: true
                    Keys.onSpacePressed: root.vol.chooseDevice(dev.modelData.key)
                    Keys.onReturnPressed: root.vol.chooseDevice(dev.modelData.key)
                    Accessible.role: Accessible.RadioButton
                    Accessible.name: dev.modelData.label
                    Accessible.checked: dev.modelData.isDefault
                    Rectangle {
                        anchors.fill: parent
                        radius: Style.radius
                        color: dev.modelData.isDefault ? Qt.rgba(Style.accent.r, Style.accent.g, Style.accent.b, 0.28)
                            : dTap.pressed ? Style.cardPress : dHover.hovered ? Style.cardHover : Style.card
                        Behavior on color { ColorAnimation { duration: Style.hoverDuration } }
                        border.width: dev.activeFocus ? 2 : (dev.modelData.isDefault ? 1 : 0)
                        border.color: dev.activeFocus ? Style.text : Style.accent
                    }
                    QsIcon {
                        x: 14
                        anchors.verticalCenter: parent.verticalCenter
                        width: 22; height: 22
                        name: dev.modelData.icon
                    }
                    Column {
                        anchors { left: parent.left; leftMargin: 48; right: tick.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
                        Text {
                            width: parent.width
                            text: dev.modelData.label
                            elide: Text.ElideRight
                            color: Style.text
                            font.pixelSize: 13
                            font.weight: dev.modelData.isDefault ? Font.DemiBold : Font.Normal
                            renderType: Text.NativeRendering
                        }
                        Text {
                            width: parent.width
                            visible: dev.modelData.sub !== ""
                            text: dev.modelData.sub
                            elide: Text.ElideRight
                            color: Style.dim
                            font.pixelSize: 11
                            renderType: Text.NativeRendering
                        }
                    }
                    QsIcon {
                        id: tick
                        anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter }
                        width: 18; height: 18
                        name: "checkmark-symbolic"
                        visible: dev.modelData.isDefault
                    }
                    HoverHandler { id: dHover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { id: dTap; onTapped: root.vol.chooseDevice(dev.modelData.key) }
                }
            }
        }

        // ================= notifications page =================
        Item {
            id: notifPage
            anchors.fill: parent
            visible: card.notifT > 0
            opacity: card.notifT
            transform: Translate { x: (1 - card.notifT) * 24 }

            RowLayout {
                id: nHead
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: Style.margin }
                spacing: 6
                IconButton { iconName: "go-previous-symbolic"; tip: Style.t("Back"); onClicked: root.page = 0 }
                Text {
                    Layout.fillWidth: true
                    text: Style.t("Notifications")
                    color: Style.text
                    font.pixelSize: 15
                    font.weight: Font.DemiBold
                    renderType: Text.NativeRendering
                }
                IconButton {
                    visible: root.hasNotif && root.notif.count > 0
                    iconName: "edit-clear-all-symbolic"
                    tip: Style.t("Clear all")
                    onClicked: root.notif.clearAll()
                }
            }
            ListView {
                anchors { left: parent.left; right: parent.right; top: nHead.bottom; bottom: parent.bottom; margins: Style.margin; topMargin: 6 }
                clip: true
                spacing: 4
                model: root.hasNotif ? root.notif.model : null
                boundsBehavior: Flickable.StopAtBounds
                delegate: Item {
                    id: nd
                    required property int index
                    required property string summary
                    required property string body
                    required property string applicationName
                    required property string applicationIconName
                    width: ListView.view.width
                    height: Math.max(56, nCol.implicitHeight + 20)
                    Rectangle { anchors.fill: parent; radius: Style.radius; color: Style.card }
                    QsIcon {
                        x: 12
                        y: 12
                        width: 24; height: 24
                        name: nd.applicationIconName !== "" ? nd.applicationIconName : "dialog-information-symbolic"
                    }
                    Column {
                        id: nCol
                        anchors { left: parent.left; leftMargin: 46; right: closeBtn.left; rightMargin: 4; verticalCenter: parent.verticalCenter }
                        spacing: 1
                        Text {
                            width: parent.width
                            text: nd.applicationName
                            elide: Text.ElideRight
                            color: Style.dim
                            font.pixelSize: 11
                            renderType: Text.NativeRendering
                        }
                        Text {
                            width: parent.width
                            text: nd.summary
                            elide: Text.ElideRight
                            color: Style.text
                            font.pixelSize: 13
                            font.weight: Font.DemiBold
                            renderType: Text.NativeRendering
                        }
                        Text {
                            width: parent.width
                            visible: nd.body !== ""
                            text: nd.body
                            maximumLineCount: 2
                            wrapMode: Text.WordWrap
                            elide: Text.ElideRight
                            color: Style.dim
                            font.pixelSize: 12
                            textFormat: Text.PlainText
                            renderType: Text.NativeRendering
                        }
                    }
                    IconButton {
                        id: closeBtn
                        anchors { right: parent.right; rightMargin: 6; top: parent.top; topMargin: 6 }
                        implicitWidth: 28; implicitHeight: 28
                        iconName: "window-close-symbolic"
                        iconSize: 14
                        tip: Style.t("Dismiss")
                        onClicked: root.notif.close(nd.index)
                    }
                }
                Text {
                    anchors.centerIn: parent
                    visible: !root.hasNotif || root.notif.count === 0
                    text: Style.t("No notifications")
                    color: Style.dim
                    font.pixelSize: 13
                    renderType: Text.NativeRendering
                }
            }
        }
    }
}
