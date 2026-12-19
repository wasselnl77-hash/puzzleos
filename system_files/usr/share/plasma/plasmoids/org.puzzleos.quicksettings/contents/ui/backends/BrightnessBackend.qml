// Screen brightness. Module: org.kde.plasma.private.brightnesscontrolplugin (powerdevil 6.8.4:
// ScreenBrightnessControl.isBrightnessAvailable / displays / setBrightness(displayName, value)).
import QtQuick
import QtQml
import org.kde.plasma.private.brightnesscontrolplugin

Item {
    id: root
    visible: false

    property real value: 0
    readonly property bool available: ctl.isBrightnessAvailable && inst.count > 0

    function setValue(v) {
        const internal = hasInternal()
        for (let i = 0; i < inst.count; i++) {
            const o = inst.objectAt(i)
            if (!o || (internal && !o.isInternalDisplay) || o.max <= 0) continue
            ctl.setBrightness(o.displayName, Math.round(Math.max(0, Math.min(1, v)) * o.max))
        }
    }
    function hasInternal() {
        for (let i = 0; i < inst.count; i++) if (inst.objectAt(i) && inst.objectAt(i).isInternalDisplay) return true
        return false
    }
    function recompute() {
        const internal = hasInternal()
        let sum = 0, n = 0
        for (let i = 0; i < inst.count; i++) {
            const o = inst.objectAt(i)
            if (!o || (internal && !o.isInternalDisplay) || o.max <= 0) continue
            sum += o.brightness / o.max
            n++
        }
        value = n > 0 ? sum / n : 0
    }
    Timer { id: t; interval: 0; onTriggered: root.recompute() }

    ScreenBrightnessControl { id: ctl; isSilent: true }

    Instantiator {
        id: inst
        model: ctl.displays
        delegate: QtObject {
            readonly property string displayName: model.displayName
            readonly property bool isInternalDisplay: model.isInternal
            readonly property int brightness: model.brightness
            readonly property int max: model.maxBrightness
            onBrightnessChanged: t.restart()
            onMaxChanged: t.restart()
        }
        onObjectAdded: t.restart()
        onObjectRemoved: t.restart()
    }
}
