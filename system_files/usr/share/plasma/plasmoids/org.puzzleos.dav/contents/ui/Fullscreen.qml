import QtQuick
import org.kde.taskmanager as TaskManager

Item {
    id: watcher
    property bool covered: false
    function look() {
        for (let i = 0; i < tasks.count; ++i) if (tasks.data(tasks.index(i, 0), TaskManager.AbstractTasksModel.IsFullScreen)) { covered = true; return }
        covered = false
    }
    TaskManager.VirtualDesktopInfo { id: desktops }
    TaskManager.ActivityInfo { id: activities }
    TaskManager.TasksModel {
        id: tasks
        filterByVirtualDesktop: true
        virtualDesktop: desktops.currentDesktop
        filterByActivity: true
        activity: activities.currentActivity
        filterByScreen: true
        screenGeometry: Qt.rect(Screen.virtualX, Screen.virtualY, Screen.width, Screen.height)
        filterMinimized: true
        groupMode: TaskManager.TasksModel.GroupDisabled
        onCountChanged: watcher.look()
        onDataChanged: watcher.look()
        onModelReset: watcher.look()
    }
    Component.onCompleted: look()
}
