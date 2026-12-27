// Updates: two pages (what is new, creator news). Nothing is installed before a button is pressed.
import QtQuick
import QtQuick.Window

Window {
    id: win
    width: 900; height: 620
    minimumWidth: 720; minimumHeight: 480
    visible: true
    title: tx("Updates")
    color: bg

    readonly property bool light: Application.styleHints.colorScheme === Qt.ColorScheme.Light
    readonly property color bg: light ? "#eff0f1" : "#202326"
    readonly property color bar: light ? "#dee0e2" : "#2a2e32"
    readonly property color hover: light ? "#cfd2d5" : "#363b40"
    readonly property color card: light ? "#fbfbfc" : "#282b30"
    readonly property color chosen: light ? "#e6daf0" : "#383043"
    readonly property color fg: light ? "#232629" : "#f2f3f4"
    readonly property color dim: light ? "#5c636a" : "#a1a9b1"
    readonly property color accent: "#9a4fcf"

    property int page: startPage
    property var sys: null
    property var apps: null
    property var news: null
    property var sw: ({"notice": true, "auto": false})
    property bool busy: false
    property real done: -1
    property string doing: ""
    property string failed: ""
    property string note: ""
    property bool gone: false
    readonly property int unread: news ? news.items.filter(function(x) { return x.unread }).length : 0
    readonly property bool looking: sys === null || apps === null
    readonly property int count: (sys && sys.state === "new" ? 1 : 0) + (apps ? apps.apps.length : 0)
    readonly property bool any: count > 0 || (apps !== null && apps.parts.length > 0)

    function tx(s) { return backend ? backend.tr(s) : s }
    function nice(d) { var p = d.split("-"); return d ? new Date(p[0], p[1] - 1, p[2]).toLocaleDateString(Qt.locale(), Qt.locale().name.startsWith("de") ? "d. MMMM yyyy" : "d MMMM yyyy") : "" }
    function look() { sys = null; apps = null; failed = ""; backend.check() }
    function install(rows, system) { failed = ""; note = ""; busy = true; done = -1; doing = ""; backend.install(JSON.stringify(rows), system) }
    function readNews() { if (page === 1 && news) backend.readNews(JSON.stringify(news.items)) }

    Component.onCompleted: { look(); backend.news() }
    onPageChanged: {
        if (page === 1) readNews()
        else if (news) { var n = news; n.items.forEach(function(x) { x.unread = false }); news = null; news = n }
    }
    onClosing: function(e) { if (backend.closing()) { e.accepted = false; gone = true; win.hide() } }
    onVisibleChanged: if (visible) gone = false
    onBusyChanged: if (busy) stop.forceActiveFocus()      // the pressed button is gone, the keyboard goes on from here
    onLookingChanged: if (!looking && activeFocusItem === null) again.forceActiveFocus()

    Connections {
        target: backend
        function onTold(what, text) {
            var d = JSON.parse(text)
            if (what === "system") { win.sys = d; backend.setKind(d.kind) }
            else if (what === "apps") win.apps = d
            else if (what === "news") { win.news = d; win.readNews() }
            else if (what === "switches") { win.sw = d; if (d.error) win.failed = d.error }
            else if (what === "progress") { win.done = d.done; win.doing = d.text }
            else if (what === "done") {
                win.busy = false
                if (win.gone) backend.finished(d.error ? win.tx("Something went wrong: ") + d.error : win.tx("The updates are installed."))
                win.look()
                win.failed = d.error
                win.note = d.stopped ? win.tx("Stopped. What was finished stays installed.") : ""
            }
        }
    }

    component Txt: Text { color: win.fg; font.family: "Noto Sans"; font.pixelSize: 13; textFormat: Text.PlainText }

    component Btn: Rectangle {
        id: btn
        property string label
        property bool primary: false
        signal clicked()
        implicitWidth: Math.max(84, t.implicitWidth + 32); implicitHeight: 34; radius: 6
        color: primary ? (area.containsMouse || activeFocus ? "#ab63db" : win.accent)
                       : (area.containsMouse || activeFocus ? (win.light ? "#bfc3c7" : "#474e55") : win.hover)
        activeFocusOnTab: true
        Accessible.role: Accessible.Button; Accessible.name: label; Accessible.onPressAction: clicked()
        Keys.onReturnPressed: clicked(); Keys.onSpacePressed: clicked()
        Txt { id: t; anchors.centerIn: parent; text: btn.label; color: btn.primary ? "#ffffff" : win.fg }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; onClicked: btn.clicked() }
    }

    component Switch: Item {
        id: s
        property string label
        property string sub
        property bool on
        signal flipped(bool to)
        width: parent.width; height: Math.max(46, texts.height + 8)
        activeFocusOnTab: true
        Accessible.role: Accessible.CheckBox; Accessible.name: label; Accessible.checked: on; Accessible.onToggleAction: flipped(!on)
        Keys.onSpacePressed: flipped(!on); Keys.onReturnPressed: flipped(!on)
        Column {
            id: texts
            anchors.verticalCenter: parent.verticalCenter; width: parent.width - 70; spacing: 2
            Txt { text: s.label }
            Txt { text: s.sub; color: win.dim; font.pixelSize: 12; width: parent.width; wrapMode: Text.Wrap }
        }
        Rectangle {
            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
            width: 42; height: 22; radius: 11; color: s.on ? win.accent : (win.light ? "#aeb3b8" : "#4a5157")
            border.width: s.activeFocus ? 2 : 0; border.color: win.fg
            Rectangle { x: s.on ? 22 : 2; y: 2; width: 18; height: 18; radius: 9; color: "#ffffff"; Behavior on x { NumberAnimation { duration: 90 } } }
        }
        MouseArea { anchors.fill: parent; onClicked: s.flipped(!s.on) }
    }

    component Tab: Rectangle {
        id: tab
        property string label
        property int number
        property int index
        width: 164; height: 38; radius: 6
        color: win.page === index ? win.chosen : (a.containsMouse || activeFocus ? win.hover : "transparent")
        activeFocusOnTab: true
        Accessible.role: Accessible.PageTab; Accessible.name: label; Accessible.onPressAction: win.page = index
        Keys.onReturnPressed: win.page = index; Keys.onSpacePressed: win.page = index
        Txt { x: 14; anchors.verticalCenter: parent.verticalCenter; text: tab.label; font.pixelSize: 14 }
        Rectangle {
            visible: tab.number > 0
            anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
            width: Math.max(20, nr.implicitWidth + 12); height: 20; radius: 10; color: win.accent
            Txt { id: nr; anchors.centerIn: parent; text: tab.number; color: "#ffffff"; font.pixelSize: 11; font.bold: true }
        }
        MouseArea { id: a; anchors.fill: parent; hoverEnabled: true; onClicked: win.page = tab.index }
    }

    component Page: Flickable {
        id: flick
        default property alias content: col.data
        anchors { left: side.right; right: parent.right; top: parent.top; bottom: parent.bottom }
        contentHeight: col.height + 48; clip: true; boundsBehavior: Flickable.StopAtBounds
        Column { id: col; x: 32; y: 24; width: flick.width - 64; spacing: 12 }
        Rectangle {
            visible: flick.contentHeight > flick.height
            parent: flick; anchors.right: parent.right; anchors.rightMargin: 4; width: 5; radius: 2; color: win.dim; opacity: .5
            y: flick.visibleArea.yPosition * flick.height; height: flick.visibleArea.heightRatio * flick.height
        }
    }

    Rectangle {
        id: side
        width: 188; height: parent.height; color: win.bar
        Column {
            x: 12; y: 20; spacing: 4
            Tab { label: win.tx("Updates"); index: 0; number: win.count }
            Tab { label: win.tx("News"); index: 1; number: win.page === 1 ? 0 : win.unread }
        }
    }

    Page {
        visible: win.page === 0
        Item {
            width: parent.width; height: Math.max(head.height, 40)
            Column {
                id: head
                width: parent.width - buttons.width - 16; spacing: 6
                Txt {
                    width: parent.width; wrapMode: Text.Wrap; font.pixelSize: 25; font.bold: true
                    text: win.busy ? win.tx("Installing") : win.looking ? win.tx("Looking for updates")
                        : win.any ? (win.count === 1 ? win.tx("One update") : win.count ? win.tx("%1 updates").arg(win.count) : win.tx("Small updates"))
                        : win.sys.state === "ready" ? win.tx("Ready for a restart")
                        : win.sys.error || win.apps.error ? win.tx("Could not look")
                        : win.sys.state === "unknown" ? win.tx("Your apps are up to date") : win.tx("Everything is up to date")
                }
                Txt {
                    width: parent.width; wrapMode: Text.Wrap; font.pixelSize: 14; color: win.dim
                    text: win.busy ? win.tx("You can close this window, it goes on without it.")
                        : win.sw.auto ? win.tx("Updates install by themselves.") : win.tx("Nothing is installed until you press a button.")
                }
            }
            Row {
                id: buttons
                anchors.right: parent.right; spacing: 8
                Btn { id: again; visible: !win.busy && !win.looking; label: win.tx("Look again"); onClicked: { win.note = ""; win.look() } }
                Btn { id: stop; visible: win.busy; label: win.tx("Stop"); onClicked: backend.stop() }
                Btn {
                    visible: !win.busy && !win.looking && win.any; primary: true; label: win.tx("Install all")
                    onClicked: win.install(win.apps.parts.concat(win.apps.apps), win.sys.state === "new")
                }
            }
        }
        Column {
            visible: win.busy; width: parent.width; spacing: 6
            Rectangle {
                width: parent.width; height: 6; radius: 3; color: win.hover; clip: true
                Rectangle {
                    id: fill
                    height: 6; radius: 3; color: win.accent
                    width: win.done < 0 ? parent.width / 4 : parent.width * win.done
                    SequentialAnimation on x {
                        running: win.busy && win.done < 0 && win.visible; loops: Animation.Infinite
                        onRunningChanged: if (!running) fill.x = 0
                        NumberAnimation { from: 0; to: fill.parent.width * .75; duration: 1100; easing.type: Easing.InOutQuad }
                        NumberAnimation { to: 0; duration: 1100; easing.type: Easing.InOutQuad }
                    }
                }
            }
            Txt { text: win.doing; color: win.dim }
        }
        Txt { visible: win.failed !== ""; width: parent.width; wrapMode: Text.Wrap; color: win.light ? "#b3261e" : "#ff8f85"; text: win.failed }
        Txt { visible: win.note !== ""; width: parent.width; wrapMode: Text.Wrap; color: win.dim; text: win.note }

        Rectangle {
            visible: win.sys !== null; width: parent.width; height: Math.max(76, st.height + 28); radius: 8; color: win.card
            Image { id: logo; x: 16; anchors.verticalCenter: parent.verticalCenter; width: 44; height: 44; sourceSize.width: 88; sourceSize.height: 88
                source: "file:///usr/share/icons/hicolor/scalable/apps/puzzleos-logo.svg" }
            Column {
                id: st
                anchors { left: logo.right; leftMargin: 16; right: act.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                spacing: 3
                Txt { text: "PuzzleOS"; font.pixelSize: 15; font.bold: true }
                Txt {
                    width: parent.width; wrapMode: Text.Wrap; color: win.dim
                    text: !win.sys ? "" : win.sys.state === "new"
                        ? (win.sys.kind === "own" ? win.tx("There is a newer base. Your system is built again from your recipe.")
                           : win.tx("New version from %1").arg(win.nice(win.sys.date)) + (win.sys.sizeText ? ", " + win.sys.sizeText : ""))
                        : win.sys.state === "ready" ? win.tx("The new version is ready. It starts at the next restart, the old one is kept.")
                        : win.sys.state === "current" ? win.tx("Up to date, from %1").arg(win.nice(win.sys.running))
                        : win.sys.error ? win.sys.error : win.tx("This system does not say if there is something newer.")
                }
            }
            Btn {
                id: act
                anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
                visible: !win.busy && win.sys !== null && (win.sys.state === "new" || win.sys.state === "ready" || (win.sys.kind === "own" && win.sys.state === "unknown"))
                width: visible ? implicitWidth : 0
                primary: win.sys !== null && win.sys.state === "ready"
                label: win.sys && win.sys.state === "ready" ? win.tx("Restart") : win.sys && win.sys.kind === "own" ? win.tx("Build again") : win.tx("Install")
                onClicked: {
                    if (win.sys.state !== "ready") win.install([], true)
                    else if (!backend.restart()) win.note = win.tx("Restart the computer the way you always do.")
                }
            }
        }
        Repeater {
            model: win.apps ? win.apps.apps : []
            Rectangle {
                id: row
                required property var modelData
                width: parent.width; height: 60; radius: 8; color: win.card
                Image { id: pic; x: 20; anchors.verticalCenter: parent.verticalCenter; width: 36; height: 36; sourceSize.width: 72; sourceSize.height: 72
                    source: row.modelData.icon ? "file://" + row.modelData.icon : "" }
                Column {
                    anchors { left: pic.right; leftMargin: 20; right: one.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                    spacing: 2
                    Txt { text: row.modelData.name; font.pixelSize: 14; width: parent.width; elide: Text.ElideRight }
                    Txt {
                        color: win.dim; font.pixelSize: 12; width: parent.width; elide: Text.ElideRight
                        text: (row.modelData.new && row.modelData.new !== row.modelData.old
                               ? (row.modelData.old ? row.modelData.old + " → " : "") + row.modelData.new : win.tx("New build")) + ", " + row.modelData.size
                    }
                }
                Btn { id: one; anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
                    visible: !win.busy; label: win.tx("Install"); onClicked: win.install([row.modelData], false) }
            }
        }
        Txt {
            visible: win.apps !== null && win.apps.parts.length > 0; width: parent.width; wrapMode: Text.Wrap; color: win.dim
            text: win.apps && win.apps.parts.length === 1 ? win.tx("One part that apps need is newer too. \"Install all\" takes it along.")
                : win.tx("%1 parts that apps need are newer too. \"Install all\" takes them along.").arg(win.apps ? win.apps.parts.length : 0)
        }
        Txt { visible: win.apps !== null && win.apps.error !== "" && !(win.sys !== null && win.sys.error === win.apps.error); width: parent.width; wrapMode: Text.Wrap; color: win.dim; text: win.apps ? win.apps.error : "" }
        Item { width: 1; height: 6 }
        Switch {
            label: win.tx("Tell me about updates"); sub: win.tx("One short notice when there is a new version. It installs nothing.")
            on: win.sw.notice; onFlipped: function(to) { backend.switch("notice", to) }
        }
        Switch {
            label: win.tx("Install updates by themselves"); sub: win.tx("In the background, while you work. The system part still waits for your next restart.")
            on: win.sw.auto; onFlipped: function(to) { win.failed = ""; backend.switch("auto", to) }
        }
    }

    Page {
        visible: win.page === 1
        Txt { text: win.tx("News"); font.pixelSize: 25; font.bold: true }
        Txt { text: win.tx("From the maker of PuzzleOS."); font.pixelSize: 14; color: win.dim }
        Txt { visible: win.news === null; text: win.tx("Loading"); color: win.dim }
        Txt {
            visible: win.news !== null && (win.news.error !== "" || !win.news.items.length); width: parent.width; wrapMode: Text.Wrap; color: win.dim
            text: win.news && win.news.items.length ? win.tx("No connection. These are the news from last time.") : win.tx("Nothing here right now.")
        }
        Repeater {
            model: win.news ? win.news.items : []
            Rectangle {
                id: item
                required property var modelData
                width: parent.width; height: inner.height + 20; radius: 8; color: win.card; clip: true
                Column {
                    id: inner
                    width: parent.width
                    Image {
                        visible: item.modelData.banner !== ""; width: parent.width; height: visible ? width / 3 : 0; fillMode: Image.PreserveAspectCrop
                        source: item.modelData.banner ? "file://" + item.modelData.banner : ""; asynchronous: true; sourceSize.width: 1200
                        Accessible.ignored: true
                    }
                    Column {
                        x: 20; width: parent.width - 40; topPadding: 16; spacing: 6
                        Row {
                            spacing: 8
                            Rectangle { visible: item.modelData.unread; width: 8; height: 8; radius: 4; color: win.accent; anchors.verticalCenter: parent.verticalCenter }
                            Txt { color: win.dim; font.pixelSize: 12; text: (item.modelData.about ? item.modelData.about + ", " : "") + win.nice(item.modelData.date) }
                        }
                        Txt { text: item.modelData.title; font.pixelSize: 18; font.bold: true; width: parent.width; wrapMode: Text.Wrap }
                        Txt { text: item.modelData.text; width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.15 }
                        Item { width: 1; height: 2 }
                        Btn { visible: item.modelData.link !== ""; label: win.tx("Open %1").arg(item.modelData.host); onClicked: backend.open(item.modelData.link) }
                    }
                }
            }
        }
    }
}
