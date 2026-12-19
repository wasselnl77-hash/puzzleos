import QtQuick
Item {
    visible: false
    property bool available: true
    property int percent: 82
    property bool pluggedIn: false
    property string chargeState: "discharging"
    property real remainingMinutes: 213
    readonly property string iconName: "battery-" + ("000" + Math.min(100, Math.round(percent / 10) * 10)).slice(-3) + (chargeState === "charging" ? "-charging" : "") + "-symbolic"
}
