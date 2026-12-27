// DAV: nine small bars in the panel that move with the sound of one app. Off until switched on in Welcome.
// SPDX-License-Identifier: Apache-2.0
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.components as PC
import org.kde.plasma.plasma5support as P5

PlasmoidItem {
    id: root
    property string address: ""      // from the helper: only this user knows its key
    property string key: ""
    property var bars: [0, 0, 0, 0, 0, 0, 0, 0, 0]
    property var apps: []
    property string seq: "0"
    property var call: null
    readonly property string app: Plasmoid.configuration.App

    toolTipMainText: "DAV"
    function t(text) { return i18n(text) }
    toolTipSubText: app === "auto" ? t("Follows your music") : app === "everything" ? t("Follows everything") : t("Follows %1").replace("%1", app)
    preferredRepresentation: compactRepresentation
    readonly property bool asleep: watcher.item ? watcher.item.covered : false
    onAppChanged: next()
    onAsleepChanged: next()
    onExpandedChanged: if (expanded) loadApps()
    Component.onCompleted: start()

    // Asks for the next picture. The answer only comes when the sound has changed.
    function next() {
        if (call) { call.onreadystatechange = null; call.abort(); call = null }
        if (asleep) return
        if (!address) { start(); return }
        const x = new XMLHttpRequest(); call = x
        x.onreadystatechange = () => {
            if (x.readyState !== XMLHttpRequest.DONE || x !== call) return
            call = null
            if (x.status !== 200) { bars = bars.map(() => 0); address = ""; again.start(); return }
            const a = x.responseText.split(";"); seq = a[0]; bars = a[1].split(",").map(Number); next()
        }
        x.open("GET", address + "/next?key=" + key + "&seq=" + seq + "&app=" + encodeURIComponent(app)); x.send()
    }
    function loadApps() {
        const x = new XMLHttpRequest()
        x.onreadystatechange = () => { if (x.readyState === XMLHttpRequest.DONE && x.status === 200) apps = x.responseText.split("\n").filter(a => a) }
        x.open("GET", address + "/apps?key=" + key); x.send()
    }

    // a full-screen game or video hides the bar: sleep
    Loader { id: watcher; source: "Fullscreen.qml" }
    Timer { id: again; interval: 1000; onTriggered: root.start() }
    function start() { if (!asleep) helper.connectSource(helper.command) }
    P5.DataSource {
        id: helper
        readonly property string command: "/usr/libexec/puzzle-dav start"
        engine: "executable"
        onNewData: (source, data) => {
            disconnectSource(source)
            const a = (data["stdout"] || "").trim().split(" ")
            if (a.length !== 2) { again.interval = 30000; again.start(); return }
            again.interval = 1000; root.seq = "0"; root.key = a[1]; root.address = "http://127.0.0.1:" + a[0]; root.next()
        }
    }

    compactRepresentation: MouseArea {
        readonly property bool vertical: Plasmoid.formFactor === PlasmaCore.Types.Vertical
        Layout.minimumWidth: vertical ? 0 : 47
        Layout.preferredWidth: vertical ? -1 : 47
        Layout.minimumHeight: vertical ? 40 : 0
        Layout.preferredHeight: vertical ? 40 : -1
        onClicked: root.expanded = !root.expanded
        Row {
            id: row
            anchors.centerIn: parent
            height: Math.min(30, parent.height - 4)
            spacing: 1
            Repeater {
                model: 9
                Rectangle {
                    required property int index
                    width: 3
                    height: 2 + Math.round((row.height - 2) * root.bars[index] / 100)
                    y: row.height - height
                    color: Kirigami.Theme.textColor
                }
            }
        }
    }

    fullRepresentation: ColumnLayout {
        id: pop
        Layout.preferredWidth: Kirigami.Units.gridUnit * 13
        Layout.minimumHeight: implicitHeight      // grows when an app joins the list
        Layout.preferredHeight: implicitHeight
        Layout.maximumHeight: implicitHeight
        spacing: Kirigami.Units.smallSpacing
        Kirigami.Heading { level: 4; text: root.t("Follow"); Layout.margins: Kirigami.Units.smallSpacing }
        Repeater {
            model: {
                const l = [["auto", root.t("My music (automatic)")], ["everything", root.t("Everything")]]
                const names = root.apps.slice()
                if (root.app !== "auto" && root.app !== "everything" && !names.includes(root.app)) names.push(root.app)
                return l.concat(names.map(a => [a, a]))
            }
            PC.RadioButton {
                required property var modelData
                Layout.fillWidth: true
                Layout.leftMargin: Kirigami.Units.smallSpacing
                text: modelData[1]
                checked: root.app === modelData[0]
                indicator: Rectangle {      // the theme's own empty circle can hardly be seen on the dark popup
                    x: 0; y: (parent.height - height) / 2
                    implicitWidth: 16; implicitHeight: 16; radius: 8; color: "transparent"
                    border.color: parent.checked ? Kirigami.Theme.highlightColor : Kirigami.Theme.textColor
                    opacity: parent.checked || parent.hovered || parent.visualFocus ? 1 : .55
                    Rectangle { anchors.centerIn: parent; width: 8; height: 8; radius: 4; color: Kirigami.Theme.highlightColor; visible: parent.parent.checked }
                }
                onClicked: Plasmoid.configuration.App = modelData[0]
            }
        }
        PC.Label { Layout.fillWidth: true; Layout.margins: Kirigami.Units.smallSpacing; wrapMode: Text.Wrap; opacity: .6; font: Kirigami.Theme.smallFont; text: root.t("An app shows up here once it plays something.") }
        Item { Layout.fillHeight: true }
    }
}
