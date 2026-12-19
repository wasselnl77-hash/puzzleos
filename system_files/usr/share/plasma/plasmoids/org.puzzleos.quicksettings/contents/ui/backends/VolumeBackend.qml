// Output volume + output device choice.
// Module: org.kde.plasma.private.volume (plasma-pa 6.8.4: PreferredDevice, PulseAudio, SinkModel,
// PulseObjectFilterModel; sink properties volume/muted/default/description/ports/activePortIndex).
import QtQuick
import QtQml
import org.kde.plasma.private.volume

Item {
    id: root
    visible: false

    readonly property var sink: PreferredDevice.sink
    readonly property bool available: !!sink && sink.name !== "auto_null"
    readonly property real volume: available ? Math.max(0, Math.min(1, sink.volume / PulseAudio.NormalVolume)) : 0
    readonly property bool muted: available ? sink.muted : false
    readonly property string iconName: {
        if (muted || volume <= 0) return "audio-volume-muted-symbolic"
        if (volume < 0.34) return "audio-volume-low-symbolic"
        if (volume < 0.67) return "audio-volume-medium-symbolic"
        return "audio-volume-high-symbolic"
    }
    // Label for the active output: the active port when the device has several ("Headphones"),
    // otherwise the device description.
    readonly property string deviceName: {
        if (!available) return ""
        const ports = sink.ports || []
        const i = sink.activePortIndex
        if (ports.length > 1 && i >= 0 && i < ports.length && ports[i].description) return ports[i].description
        return sink.description || sink.name
    }
    readonly property string deviceIcon: /head|kopf/i.test(deviceName) ? "audio-headphones-symbolic" : "audio-speakers-symbolic"

    // [{ key, label, sub, icon, isDefault }]: one entry per sink, or per port when a sink has several.
    property var devices: []

    function setVolume(v) {
        if (!available) return
        sink.volume = Math.round(Math.max(0, Math.min(1, v)) * PulseAudio.NormalVolume)
        if (v > 0 && sink.muted) sink.muted = false
    }
    function toggleMute() {
        if (available) sink.muted = !sink.muted
    }
    function chooseDevice(key) {
        const parts = String(key).split(":")
        const sinkIndex = Number(parts[0])
        const port = Number(parts[1])
        for (let i = 0; i < inst.count; i++) {
            const o = inst.objectAt(i)
            if (o && o.pulse && o.pulse.index === sinkIndex) {
                o.pulse.default = true
                if (port >= 0) o.pulse.activePortIndex = port
                return
            }
        }
    }

    Timer { id: rebuildTimer; interval: 0; onTriggered: root.rebuild() }
    function schedule() { rebuildTimer.restart() }

    function rebuild() {
        const out = []
        for (let i = 0; i < inst.count; i++) {
            const o = inst.objectAt(i)
            if (!o || !o.pulse) continue
            const s = o.pulse
            const ports = s.ports || []
            if (ports.length > 1) {
                for (let p = 0; p < ports.length; p++) {
                    const label = ports[p].description || ports[p].name
                    out.push({
                        key: s.index + ":" + p,
                        label: label,
                        sub: o.label,
                        icon: /head/i.test(label + " " + ports[p].name) ? "audio-headphones-symbolic" : "audio-speakers-symbolic",
                        isDefault: s.default && s.activePortIndex === p
                    })
                }
            } else {
                out.push({ key: s.index + ":-1", label: o.label, sub: "", icon: "audio-speakers-symbolic", isDefault: s.default })
            }
        }
        devices = out
    }

    Instantiator {
        id: inst
        model: PulseObjectFilterModel {
            filterOutInactiveDevices: true
            filterVirtualDevices: true
            sourceModel: SinkModel {}
        }
        delegate: QtObject {
            readonly property var pulse: model.PulseObject
            readonly property string label: model.Description || model.Name || ""
            readonly property bool isDefault: pulse ? pulse.default : false
            readonly property int portIndex: pulse ? pulse.activePortIndex : -1
            onIsDefaultChanged: root.schedule()
            onPortIndexChanged: root.schedule()
            onLabelChanged: root.schedule()
        }
        onObjectAdded: root.schedule()
        onObjectRemoved: root.schedule()
    }
}
