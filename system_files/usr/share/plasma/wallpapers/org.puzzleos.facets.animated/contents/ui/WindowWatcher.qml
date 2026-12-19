// Loaded on demand (Loader in main.qml): true while a maximized or full-screen window on this screen,
// desktop and activity covers the wallpaper. If the module is missing the Loader fails and the wallpaper
// simply never pauses.
import QtQuick
import org.kde.taskmanager as TaskManager

Item {
    id: watcher
    property rect screenRect: Qt.rect(0, 0, 0, 0)
    property bool covered: false

    function recompute() {
        for (var i = 0; i < tasks.count; ++i) {
            var idx = tasks.index(i, 0)
            if (tasks.data(idx, TaskManager.AbstractTasksModel.IsMaximized)
                    || tasks.data(idx, TaskManager.AbstractTasksModel.IsFullScreen)) {
                covered = true
                return
            }
        }
        covered = false
    }

    TaskManager.TasksModel {
        id: tasks
        filterByVirtualDesktop: true
        filterByScreen: true
        filterByActivity: true
        filterMinimized: true
        screenGeometry: watcher.screenRect
        groupMode: TaskManager.TasksModel.GroupDisabled
        onCountChanged: watcher.recompute()
        onDataChanged: watcher.recompute()
        onModelReset: watcher.recompute()
    }
    Component.onCompleted: recompute()
}
