// Do Not Disturb. Module: org.kde.notificationmanager (plasma-workspace 6.8.4, libnotificationmanager:
// Settings.notificationsInhibitedUntil/save/revokeApplicationInhibitions, Server.inhibited). The same writes the
// notifications applet makes (applets/notifications/global/Globals.qml revokeInhibitions + toggle at line ~786).
import QtQuick
import org.kde.notificationmanager as NotificationManager

Item {
    id: root
    visible: false

    NotificationManager.Settings { id: settings }

    readonly property bool available: NotificationManager.Server.valid
    readonly property bool on: NotificationManager.Server.inhibited

    function set(enable) {
        if (enable) {
            const d = new Date()
            d.setFullYear(d.getFullYear() + 1)   // "until turned off", like the applet
            settings.notificationsInhibitedUntil = d
        } else {
            settings.notificationsInhibitedUntil = undefined
            settings.revokeApplicationInhibitions()
        }
        settings.save()
    }
}
