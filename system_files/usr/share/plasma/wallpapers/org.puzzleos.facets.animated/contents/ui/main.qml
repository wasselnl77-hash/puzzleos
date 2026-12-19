// PuzzleOS Facets (animated): the static wallpaper's low-poly mesh with a colour wave that sweeps left to right,
// then top to bottom, and loops. Rendered on the GPU (see FacetsView.qml); off by default.
import QtQuick
import org.kde.plasma.plasmoid

WallpaperItem {
    id: root

    accentColor: "#9a4fcf"

    readonly property real periodSeconds: Math.max(20, root.configuration.Period)
    readonly property bool covered: watcherLoader.item ? watcherLoader.item.covered : false
    readonly property bool shown: root.Window.window ? root.Window.window.visible : true

    FacetsView {
        id: view
        anchors.fill: parent
    }

    // One loop = `periodSeconds`. Stopping keeps the current position; starting again continues from there.
    NumberAnimation {
        id: loop
        target: view
        property: "tau"
        from: 0
        to: 1
        duration: root.periodSeconds * 1000
        loops: Animation.Infinite
        running: root.shown && !(root.configuration.PauseWhenCovered && root.covered)
    }

    Loader {
        id: watcherLoader
        active: root.configuration.PauseWhenCovered
        source: "WindowWatcher.qml"
        onLoaded: item.screenRect = Qt.binding(function() {
            return Qt.rect(Screen.virtualX, Screen.virtualY, Screen.width, Screen.height)
        })
    }
}
