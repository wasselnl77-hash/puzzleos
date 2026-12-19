import QtQuick
Item {
    visible: false
    property bool available: true
    readonly property alias model: lm
    readonly property int count: lm.count
    ListModel {
        id: lm
        ListElement { summary: "Update available"; body: "PuzzleOS 20261219 can be installed. Restart when it suits you."; applicationName: "Discover"; applicationIconName: "update-high-symbolic" }
        ListElement { summary: "Snapshot done"; body: "Put saved your home folder."; applicationName: "Put"; applicationIconName: "folder-symbolic" }
        ListElement { summary: "Screenshot saved"; body: ""; applicationName: "Spectacle"; applicationIconName: "spectacle" }
    }
    function close(row) { lm.remove(row) }
    function clearAll() { lm.clear() }
}
