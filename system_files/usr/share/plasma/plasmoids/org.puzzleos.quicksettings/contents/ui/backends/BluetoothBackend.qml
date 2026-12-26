// Bluetooth. Module: org.kde.bluezqt (bluez-qt: Manager.bluetoothOperational/bluetoothBlocked/adapters/connectedDevices),
// toggle logic copied from bluedevil 6.8.4 src/applet/qml/main.qml.
import QtQuick
import org.kde.bluezqt as BluezQt

Item {
    id: root
    visible: false

    readonly property bool available: BluezQt.Manager.bluetoothBlocked || BluezQt.Manager.adapters.length > 0
    readonly property bool on: BluezQt.Manager.bluetoothOperational
    readonly property string detail: {
        const d = BluezQt.Manager.connectedDevices
        if (!on) return ""
        if (d.length === 0) return ""
        return d.length === 1 ? d[0].name : i18n("%1 devices", d.length)
    }
    function setOn(enable) {
        BluezQt.Manager.bluetoothBlocked = !enable
        BluezQt.Manager.adapters.forEach(adapter => { adapter.powered = enable })
    }
}
