// Night Light. KWin's DBus interface via org.kde.plasma.workspace.dbus (plasma-workspace 6.8.4, components/dbus),
// property set copied from powerdevil 6.8.4 applets/brightness/NightLightItem.qml; suspend/resume through
// NightLightInhibitor from org.kde.plasma.private.brightnesscontrolplugin.
import QtQuick
import org.kde.plasma.workspace.dbus as DBus
import org.kde.plasma.private.brightnesscontrolplugin

Item {
    id: root
    visible: false

    DBus.Properties {
        id: nl
        busType: DBus.BusType.Session
        service: "org.kde.KWin.NightLight"
        path: "/org/kde/KWin/NightLight"
        iface: "org.kde.KWin.NightLight"
    }

    readonly property bool available: Boolean(nl.properties.available)
    readonly property bool configured: Boolean(nl.properties.enabled)
    readonly property bool running: Boolean(nl.properties.running)
    readonly property bool inhibited: Boolean(nl.properties.inhibited)
    readonly property bool inhibitedByUs: NightLightInhibitor.inhibited
    readonly property int temperature: Number(nl.properties.currentTemperature)
    // On = configured and currently applying (not suspended).
    readonly property bool on: configured && running && !inhibited
    // Can the tile toggle it? Only if it is configured and not suspended by something else.
    readonly property bool togglable: configured && (!inhibited || inhibitedByUs)
    function toggle() { NightLightInhibitor.toggleInhibition() }
}
