// Keep awake: starts and stops our user service puzzleos-keep-awake.service (/usr/bin/keep-awake). On = the service owns its
// D-Bus name. Module: org.kde.plasma.workspace.dbus (DBusServiceWatcher, SessionBus; checked in Plasma 6.8.4).
import QtQuick
import org.kde.plasma.workspace.dbus as DBus

Item {
    id: root
    visible: false

    readonly property bool available: true
    readonly property bool on: watcher.registered

    DBus.DBusServiceWatcher {
        id: watcher
        busType: DBus.BusType.Session
        watchedService: "org.puzzleos.KeepAwake"
    }

    function set(enable) {
        DBus.SessionBus.asyncCall({
            "service": "org.freedesktop.systemd1",
            "path": "/org/freedesktop/systemd1",
            "iface": "org.freedesktop.systemd1.Manager",
            "member": enable ? "StartUnit" : "StopUnit",
            "arguments": [new DBus.string("puzzleos-keep-awake.service"), new DBus.string("replace")],
        })
    }
}
