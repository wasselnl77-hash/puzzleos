// Battery state. Module: org.kde.plasma.private.battery (plasma-workspace 6.8.4, components/batterycontrol:
// BatteryControlModel hasInternalBatteries/hasCumulative/percent/state/pluggedIn/smoothedRemainingMsec).
import QtQuick
import org.kde.plasma.private.battery

Item {
    id: root
    visible: false

    BatteryControlModel { id: bat }

    readonly property bool available: bat.hasInternalBatteries && bat.hasCumulative
    readonly property int percent: Math.max(0, bat.percent)
    readonly property bool pluggedIn: bat.pluggedIn
    // "charging" | "discharging" | "full" | "idle"
    readonly property string chargeState: {
        switch (bat.state) {
        case BatteryControlModel.Charging: return "charging"
        case BatteryControlModel.Discharging: return "discharging"
        case BatteryControlModel.FullyCharged: return "full"
        default: return "idle"
        }
    }
    readonly property real remainingMinutes: Number(bat.smoothedRemainingMsec) / 60000
    readonly property string iconName: {
        const step = Math.min(100, Math.round(percent / 10) * 10)
        return "battery-" + ("000" + step).slice(-3) + (chargeState === "charging" ? "-charging" : "") + "-symbolic"
    }
}
