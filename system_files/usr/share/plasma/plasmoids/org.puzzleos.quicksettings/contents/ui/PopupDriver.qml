import QtQuick

// Open/close choreography, kept free of KDE modules so the preview harness runs the very same code.
//
//  intro      linear 0..1 over open + stagger; every row maps it through OutCubic (Style.reveal).
//  containerP own-animation mode only: whole card slides 16 px and fades (OutCubic open, InCubic close).
//
// All animations only change opacity/translate of already laid-out items. Reversing continues from the
// current value (the animations have no `from`), so an interrupted open/close never snaps.
Item {
    id: driver
    visible: false

    property var content                // QsContent
    property var win                       // window-like: bool `visible`, optional requestActivate()
    property bool ownAnimation: false

    property bool wantOpen: false        // logical state: what the user asked for
    property bool openedByHover: false
    readonly property bool animating: introAnim.running || openAnim.running || closeAnim.running

    function open(byHover) {
        closeAnim.stop()
        wantOpen = true
        openedByHover = byHover
        if (!win.visible) {
            content.reset()
            content.intro = 0
            content.containerP = ownAnimation ? 0 : 1
            win.visible = true
            if (!byHover) {
                if (win.requestActivate) win.requestActivate()
                content.forceActiveFocus()
            }
        }
        introAnim.duration = Style.introTotal()
        introAnim.restart()
        if (ownAnimation) {
            openAnim.duration = Math.round(Style.openDuration * Math.max(0.3, 1 - content.containerP))
            openAnim.restart()
        } else {
            content.containerP = 1
        }
    }

    function close() {
        wantOpen = false
        openedByHover = false
        introAnim.stop()
        openAnim.stop()
        if (ownAnimation && win.visible && Style.closeDuration > 0) {
            closeAnim.duration = Math.round(Style.closeDuration * Math.max(0.3, content.containerP))
            closeAnim.restart()
        } else {
            win.visible = false
        }
    }

    function toggle(wasOpen) { wasOpen ? close() : open(false) }

    // Call when the window got hidden by someone else (focus moved away, Escape handled elsewhere).
    function windowHidden() {
        introAnim.stop()
        openAnim.stop()
        closeAnim.stop()
        wantOpen = false
        openedByHover = false
        content.reset()
    }

    NumberAnimation { id: introAnim; target: driver.content; property: "intro"; to: 1; easing.type: Easing.Linear }
    NumberAnimation { id: openAnim; target: driver.content; property: "containerP"; to: 1; easing.type: Easing.OutCubic }
    NumberAnimation {
        id: closeAnim
        target: driver.content
        property: "containerP"
        to: 0
        easing.type: Easing.InCubic
        onFinished: driver.win.visible = false
    }
}
