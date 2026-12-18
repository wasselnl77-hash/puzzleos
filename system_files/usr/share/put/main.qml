// Put: timeline slider on top, your home folder as it was at that point below.
// SPDX-License-Identifier: Apache-2.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: win
    width: 920
    height: 640
    visible: true
    title: "Put"

    property var snaps: []          // snapshots, oldest first
    property int count: 0           // snaps.length; slider position == count means "Now"
    property int pos: 0
    property string folder: ""      // relative to the home folder
    property bool ghosts: false
    property string selected: ""
    property var entries: []
    property string problem: ""
    property int menuIndex: -1      // timeline position under the right-click
    readonly property bool isNow: pos >= count
    readonly property int snapNumber: isNow || count === 0 ? 0 : snaps[pos].number

    function parse(text) {
        try { return JSON.parse(text) } catch (e) { return { error: "Unreadable answer." } }
    }
    function whenText(i) {
        if (i >= count) return "Now"
        var s = snaps[i]
        var d = Qt.formatDateTime(new Date(s.epoch * 1000), "ddd d MMM yyyy, HH:mm")
        var what = s.name !== "" ? s.name : s.reason
        return d + (what !== "" ? "  -  " + what : "") + (s.pinned ? "   (pinned)" : "")
    }
    function sizeText(n) {
        if (n < 1000) return n + " B"
        if (n < 1e6) return (n / 1e3).toFixed(1) + " KB"
        if (n < 1e9) return (n / 1e6).toFixed(1) + " MB"
        return (n / 1e9).toFixed(1) + " GB"
    }
    function join(a, b) { return a === "" ? b : a + "/" + b }
    function refresh() {
        var r = parse(backend.browse(snapNumber, folder, ghosts))
        if (Array.isArray(r)) { entries = r; problem = "" } else { entries = []; problem = r.error }
    }
    function reload(keepNumber) {
        var r = parse(backend.snapshots())
        snaps = Array.isArray(r) ? r : []
        count = snaps.length
        if (keepNumber > 0) {
            for (var i = 0; i < count; i++) if (snaps[i].number === keepNumber) { pos = i; break }
        } else if (pos > count) {
            pos = count
        }
        slider.value = pos
        refresh()
    }
    function say(title, text) { msg.title = title; msgText.text = text; msg.open() }
    function putBack(snap, rel) {
        var r = parse(backend.putBack(snap, rel))
        if (r.error) say("Could not put it back", r.error)
        else say("Put back", "Your old version is next to the current one:\n\n" + r.name + "\n\n(from " + r.from + ")")
        refresh()
    }
    function openChanged(folderRel) {
        chg.folderRel = folderRel
        chg.open()
    }

    Component.onCompleted: {
        if (!info.supported) return
        folder = start.folder
        ghosts = start.ghost
        selected = start.select
        reload(0)
        if (start.snap > 0) {
            for (var i = 0; i < count; i++) if (snaps[i].number === start.snap) pos = i
        } else {
            pos = count
        }
        slider.value = pos
        refresh()
        if (start.note !== "") say("Put", start.note)
    }

    // ---- the calm "not supported" screen ---------------------------------------------------------------------
    ColumnLayout {
        anchors.centerIn: parent
        width: Math.min(parent.width - 80, 520)
        visible: !info.supported
        spacing: 14
        Label { text: "Put cannot keep old versions of your files here"; font.bold: true; font.pixelSize: 20; wrapMode: Text.Wrap; Layout.fillWidth: true }
        Label { text: info.reason; wrapMode: Text.Wrap; Layout.fillWidth: true }
        Label { text: "Nothing is wrong with your files. They are just not covered by Put."; opacity: 0.7; wrapMode: Text.Wrap; Layout.fillWidth: true }
    }

    // ---- the main window -------------------------------------------------------------------------------------
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 10
        visible: info.supported

        Label { text: "Drag the slider back in time"; font.bold: true; font.pixelSize: 16 }

        Item {
            Layout.fillWidth: true
            Layout.preferredHeight: 44
            Slider {
                id: slider
                anchors.fill: parent
                from: 0
                to: Math.max(win.count, 1)
                stepSize: 1
                snapMode: Slider.SnapAlways
                enabled: win.count > 0
                onMoved: { win.pos = Math.round(value); win.refresh() }
            }
            // ticks: taller and purple for pinned snapshots
            Repeater {
                model: win.count + 1
                Rectangle {
                    readonly property bool pinned: index < win.count && win.snaps[index].pinned
                    x: slider.leftPadding + slider.handle.width / 2 + index / Math.max(win.count, 1) * (slider.availableWidth - slider.handle.width) - width / 2
                    y: parent.height - height - 2
                    width: 2
                    height: pinned ? 12 : 6
                    color: pinned ? "#8a43c2" : palette.mid
                }
            }
            MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.RightButton
                onClicked: function (mouse) {
                    if (win.count === 0) return
                    var span = slider.availableWidth - slider.handle.width
                    var i = Math.round((mouse.x - slider.leftPadding - slider.handle.width / 2) / span * win.count)
                    i = Math.max(0, Math.min(win.count, i))
                    if (i >= win.count) return
                    win.menuIndex = i
                    timelineMenu.popup()
                }
            }
        }

        Label {
            Layout.fillWidth: true
            text: win.count === 0 ? "No snapshots yet. Put takes one every hour, so the first appears soon." : win.whenText(win.pos)
            font.pixelSize: 15
            elide: Text.ElideRight
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Button { text: "Home"; flat: true; onClicked: { win.folder = ""; win.selected = ""; win.refresh() } }
            Repeater {
                model: win.folder === "" ? [] : win.folder.split("/")
                RowLayout {
                    spacing: 4
                    Label { text: "/" }
                    Button {
                        text: modelData
                        flat: true
                        onClicked: { win.folder = win.folder.split("/").slice(0, index + 1).join("/"); win.selected = ""; win.refresh() }
                    }
                }
            }
            Item { Layout.fillWidth: true }
            Switch { text: "Ghost files"; checked: win.ghosts; onToggled: { win.ghosts = checked; win.refresh() } }
            Button { text: "What changed?"; onClicked: win.openChanged(win.folder) }
        }

        Label { visible: win.problem !== ""; text: win.problem; color: "#c0392b"; wrapMode: Text.Wrap; Layout.fillWidth: true }

        // header
        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 8
            Layout.rightMargin: 8
            Label { text: "Name"; font.bold: true; Layout.fillWidth: true }
            Label { text: "Size"; font.bold: true; Layout.preferredWidth: 90; horizontalAlignment: Text.AlignRight }
            Label { text: "Changed"; font.bold: true; Layout.preferredWidth: 150; horizontalAlignment: Text.AlignRight }
        }

        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: win.entries
            ScrollBar.vertical: ScrollBar {}
            delegate: ItemDelegate {
                id: row
                width: ListView.view.width
                height: 34
                highlighted: modelData.name === win.selected
                opacity: modelData.ghost ? 0.45 : 1
                onClicked: win.selected = modelData.name
                onDoubleClicked: {
                    if (modelData.is_dir) {
                        win.folder = win.join(win.folder, modelData.name)
                        win.selected = ""
                        win.refresh()
                    } else if (modelData.ghost) {
                        win.putBack(modelData.snapshot, win.join(win.folder, modelData.name))
                    }
                }
                TapHandler {
                    acceptedButtons: Qt.RightButton
                    onTapped: { win.selected = modelData.name; fileMenu.entry = modelData; fileMenu.popup() }
                }
                contentItem: RowLayout {
                    spacing: 8
                    Label {
                        text: (modelData.is_dir ? "▸ " : "") + modelData.name + (modelData.ghost ? "   (deleted)" : "")
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                        font.bold: modelData.is_dir
                    }
                    Label { text: modelData.is_dir ? "" : win.sizeText(modelData.size); Layout.preferredWidth: 90; horizontalAlignment: Text.AlignRight }
                    Label { text: Qt.formatDateTime(new Date(modelData.mtime * 1000), "yyyy-MM-dd HH:mm"); Layout.preferredWidth: 150; horizontalAlignment: Text.AlignRight }
                }
            }
            Label {
                anchors.centerIn: parent
                visible: win.entries.length === 0 && win.problem === ""
                text: "Nothing here" + (win.isNow ? "." : " at that time.")
                opacity: 0.6
            }
        }
    }

    // ---- menus -----------------------------------------------------------------------------------------------
    Menu {
        id: fileMenu
        property var entry: ({ name: "", is_dir: false, ghost: false, snapshot: 0 })
        MenuItem {
            text: "Put back"
            enabled: !fileMenu.entry.is_dir
            onTriggered: win.putBack(fileMenu.entry.ghost ? fileMenu.entry.snapshot : win.snapNumber,
                                     win.join(win.folder, fileMenu.entry.name))
        }
        MenuItem {
            text: "Show what changed here"
            onTriggered: win.openChanged(fileMenu.entry.is_dir ? win.join(win.folder, fileMenu.entry.name) : win.folder)
        }
    }

    Menu {
        id: timelineMenu
        MenuItem {
            text: "Pin"
            enabled: win.menuIndex >= 0 && win.menuIndex < win.count && !win.snaps[win.menuIndex].pinned
            onTriggered: {
                var n = win.snaps[win.menuIndex].number
                var r = win.parse(backend.pin(n, win.snaps[win.menuIndex].name))
                if (r.error) win.say("Could not pin", r.error)
                win.reload(win.snapNumber)
            }
        }
        MenuItem {
            text: "Rename…"
            enabled: win.menuIndex >= 0 && win.menuIndex < win.count
            onTriggered: { renameField.text = win.snaps[win.menuIndex].name; renameDialog.open() }
        }
        MenuItem {
            text: "Unpin"
            enabled: win.menuIndex >= 0 && win.menuIndex < win.count && win.snaps[win.menuIndex].pinned
            onTriggered: {
                var r = win.parse(backend.unpin(win.snaps[win.menuIndex].number))
                if (r.error) win.say("Could not unpin", r.error)
                win.reload(win.snapNumber)
            }
        }
    }

    // ---- dialogs ---------------------------------------------------------------------------------------------
    Dialog {
        id: msg
        modal: true
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.Ok
        width: Math.min(win.width - 60, 460)
        Label { id: msgText; width: parent.width; wrapMode: Text.Wrap }
    }

    Dialog {
        id: renameDialog
        modal: true
        title: "Name this moment"
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.Ok | Dialog.Cancel
        width: 380
        TextField { id: renameField; width: parent.width; maximumLength: 80; placeholderText: "For example: before the move" }
        onAccepted: {
            var keep = win.snapNumber
            var r = win.parse(backend.rename(win.snaps[win.menuIndex].number, renameField.text))
            if (r.error) win.say("Could not rename", r.error)
            win.reload(keep)
        }
    }

    Dialog {
        id: chg
        modal: true
        title: "What changed?"
        property string folderRel: ""
        anchors.centerIn: Overlay.overlay
        width: Math.min(win.width - 40, 640)
        height: Math.min(win.height - 40, 520)
        standardButtons: Dialog.Close
        onAboutToShow: {
            var m = []
            for (var i = 0; i <= win.count; i++) m.push(win.whenText(i))
            fromBox.model = m
            toBox.model = m
            fromBox.currentIndex = win.isNow ? Math.max(win.count - 1, 0) : win.pos
            toBox.currentIndex = win.count
            chg.run()
        }
        function run() {
            results.clear()
            if (win.count === 0) { summary.text = "No snapshots yet."; return }
            var a = fromBox.currentIndex, b = toBox.currentIndex
            if (a >= win.count) { summary.text = "Pick an earlier point for \"From\"."; return }
            var r = win.parse(backend.changed(win.snaps[a].number, b >= win.count ? 0 : win.snaps[b].number, folderRel))
            if (r.error) { summary.text = r.error; return }
            var kinds = [["new", "New"], ["changed", "Changed"], ["deleted", "Deleted"]]
            var total = 0
            for (var k = 0; k < kinds.length; k++) {
                var list = r[kinds[k][0]]
                for (var i = 0; i < list.length && total < 2000; i++) { results.append({ kind: kinds[k][1], path: list[i] }); total++ }
            }
            summary.text = (folderRel === "" ? "In your home folder: " : "In " + folderRel + ": ")
                + r["new"].length + " new, " + r["changed"].length + " changed, " + r["deleted"].length + " deleted"
        }
        ColumnLayout {
            anchors.fill: parent
            spacing: 8
            RowLayout {
                Label { text: "From" }
                ComboBox { id: fromBox; Layout.fillWidth: true; onActivated: chg.run() }
                Label { text: "to" }
                ComboBox { id: toBox; Layout.fillWidth: true; onActivated: chg.run() }
            }
            Label { id: summary; Layout.fillWidth: true; wrapMode: Text.Wrap; font.bold: true }
            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                model: ListModel { id: results }
                ScrollBar.vertical: ScrollBar {}
                delegate: RowLayout {
                    width: ListView.view.width
                    spacing: 10
                    Label { text: kind; Layout.preferredWidth: 70; opacity: 0.7 }
                    Label { text: path; Layout.fillWidth: true; elide: Text.ElideMiddle }
                }
            }
        }
    }
}
