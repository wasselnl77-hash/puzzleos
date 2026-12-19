// Notification history. Module: org.kde.notificationmanager (plasma-workspace 6.8.4, libnotificationmanager:
// Notifications model with roles summary/body/applicationName/applicationIconName/iconName/created; close(index)).
import QtQuick
import org.kde.notificationmanager as NotificationManager

Item {
    id: root
    visible: false

    property alias model: history
    readonly property bool available: NotificationManager.Server.valid
    readonly property int count: history.count

    NotificationManager.Notifications {
        id: history
        showExpired: true
        showDismissed: true
        showJobs: false
        sortMode: NotificationManager.Notifications.SortByDate
        groupMode: NotificationManager.Notifications.GroupDisabled
        limit: 60
    }

    function close(row) { history.close(history.index(row, 0)) }
    function clearAll() {
        for (let i = history.count - 1; i >= 0; i--) history.close(history.index(i, 0))
        history.clear(NotificationManager.Notifications.ClearExpired)
    }
}
