import QtQuick
Item {
    id: root
    visible: false
    property bool available: true
    property real volume: 0.62
    property bool muted: false
    property int writes: 0
    readonly property string iconName: muted || volume <= 0 ? "audio-volume-muted-symbolic" : volume < 0.34 ? "audio-volume-low-symbolic" : volume < 0.67 ? "audio-volume-medium-symbolic" : "audio-volume-high-symbolic"
    property string deviceName: "Headphones"
    property string deviceIcon: "audio-headphones-symbolic"
    property var devices: [
        { key: "1:0", label: "Speakers", sub: "Built-in Audio", icon: "audio-speakers-symbolic", isDefault: false },
        { key: "1:1", label: "Headphones", sub: "Built-in Audio", icon: "audio-headphones-symbolic", isDefault: true },
        { key: "2:-1", label: "HDMI / DisplayPort", sub: "", icon: "audio-speakers-symbolic", isDefault: false }
    ]
    function setVolume(v) { volume = v; writes++; if (v > 0) muted = false }
    function toggleMute() { muted = !muted }
    function chooseDevice(key) {
        const d = []
        for (const x of devices) d.push({ key: x.key, label: x.label, sub: x.sub, icon: x.icon, isDefault: x.key === key })
        devices = d
    }
}
