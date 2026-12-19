pragma Singleton
import QtQuick

// Shared look and timing. Colours and speed are written by ThemeBridge.qml (the only file that
// reads Kirigami.Theme/Units for these), so every other file runs without Kirigami in the preview.
QtObject {
    // PuzzleOS accent (user decision: fixed, no picker).
    readonly property color accent: "#9a4fcf"
    readonly property color accentText: "#ffffff"

    // Written by ThemeBridge.
    property color text: "#fcfcfc"
    property color background: "#2a2e32"
    // Plasma's global animation speed: 1 = normal, 0 = animations off (then everything just shows).
    property real speed: 1

    // Surfaces are the text colour at a low alpha, so they follow dark and light schemes.
    readonly property color card: Qt.rgba(text.r, text.g, text.b, 0.07)
    readonly property color cardHover: Qt.rgba(text.r, text.g, text.b, 0.11)
    readonly property color cardPress: Qt.rgba(text.r, text.g, text.b, 0.16)
    readonly property color dim: Qt.rgba(text.r, text.g, text.b, 0.62)
    readonly property color clear: Qt.rgba(text.r, text.g, text.b, 0)
    readonly property color line: Qt.rgba(text.r, text.g, text.b, 0.12)

    readonly property int radius: 14
    readonly property int pill: 22
    readonly property int gap: 8
    readonly property int margin: 12
    readonly property int popupWidth: 372   // 344 cut "Do Not Disturb" with the real Plasma font (VM test 2026-12-19)

    // Timing (ms), all scaled by the global animation speed.
    readonly property int openDuration: Math.round(220 * speed)
    readonly property int closeDuration: Math.round(150 * speed)
    readonly property int staggerStep: Math.round(17 * speed)
    readonly property int staggerMax: Math.round(120 * speed)
    readonly property int hoverDuration: Math.round(120 * speed)
    readonly property int pressDuration: Math.round(90 * speed)
    readonly property int pageDuration: Math.round(200 * speed)
    readonly property int knobDuration: Math.round(180 * speed)

    // Hover-open timing is input handling, not animation: not scaled.
    readonly property int hoverOpenDelay: 200
    readonly property int hoverCloseDelay: 400

    // Translation hook: KLocalizedContext's i18n() inside plasmashell, plain %1/%2 substitution elsewhere.
    function t(text) {
        const a = Array.prototype.slice.call(arguments)
        if (typeof i18n === "function") return i18n.apply(null, a)
        let out = String(text)
        for (let i = 1; i < a.length; i++) out = out.replace("%" + i, a[i])
        return out
    }

    // Eased progress of one staggered row. t = linear 0..1 over the whole intro.
    function ease(x) { x = Math.max(0, Math.min(1, x)); const y = 1 - x; return 1 - y * y * y }   // OutCubic
    function introTotal() { return openDuration + staggerMax }
    function reveal(t, row) {
        const total = introTotal()
        if (total <= 0) return 1
        const delay = Math.min(row * staggerStep, staggerMax)
        return ease((t * total - delay) / Math.max(1, openDuration))
    }
}
