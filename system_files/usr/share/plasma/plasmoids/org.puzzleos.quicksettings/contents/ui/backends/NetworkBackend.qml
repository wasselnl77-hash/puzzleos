// Wi-Fi and airplane mode. Module: org.kde.plasma.networkmanagement (plasma-nm 6.8.4: EnabledConnections,
// AvailableDevices, NetworkStatus, Handler.enableWireless/enableAirplaneMode, Configuration.airplaneModeEnabled).
import QtQuick
import org.kde.plasma.networkmanagement as PlasmaNM

Item {
    id: root
    visible: false

    PlasmaNM.EnabledConnections { id: ec }
    PlasmaNM.AvailableDevices { id: ad }
    PlasmaNM.NetworkStatus { id: ns }
    PlasmaNM.Handler { id: handler }

    readonly property bool available: ad.wirelessDeviceAvailable && ec.wirelessHwEnabled
    readonly property bool wifiOn: ec.wirelessEnabled && !PlasmaNM.Configuration.airplaneModeEnabled
    readonly property string detail: wifiOn ? String(ns.activeConnections || "") : ""
    function setWifi(on) { handler.enableWireless(on) }

    readonly property bool airplaneAvailable: ad.modemDeviceAvailable || ad.wirelessDeviceAvailable
    readonly property bool airplaneOn: PlasmaNM.Configuration.airplaneModeEnabled
    function setAirplane(on) {
        handler.enableAirplaneMode(on)
        PlasmaNM.Configuration.airplaneModeEnabled = on
    }
}
