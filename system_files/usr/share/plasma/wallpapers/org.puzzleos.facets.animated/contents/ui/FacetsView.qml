// The picture itself: two shader passes. Pass 1 (ids.frag) finds the triangle of every pixel once and is kept
// in a texture; pass 2 (facets.frag) colours it every frame from `tau` (0..1 = one full loop). No test of
// this file needs Plasma: it only uses QtQuick.
import QtQuick

Item {
    id: view

    // Position in the loop, 0..1. The shader is periodic in it, so 1 looks exactly like 0.
    property real tau: 0

    readonly property vector2d res: Qt.vector2d(Math.max(1, width), Math.max(1, height))

    Rectangle {
        anchors.fill: parent
        color: "#2a1442"
    }

    ShaderEffect {
        id: idPass
        width: view.width
        height: view.height
        property vector2d res: view.res
        fragmentShader: Qt.resolvedUrl("shaders/ids.frag.qsb")
    }

    ShaderEffectSource {
        id: idTex
        sourceItem: idPass
        hideSource: true
        live: false                      // rendered once; scheduleUpdate() below when the size changes
        smooth: false                    // ids must not be interpolated
        mipmap: false
        textureSize: Qt.size(Math.max(1, Math.round(view.width * (view.Screen.devicePixelRatio || 1))),
                             Math.max(1, Math.round(view.height * (view.Screen.devicePixelRatio || 1))))
        onSourceItemChanged: scheduleUpdate()
    }

    Connections {
        target: view
        function onWidthChanged() { idTex.scheduleUpdate() }
        function onHeightChanged() { idTex.scheduleUpdate() }
    }

    ShaderEffect {
        anchors.fill: parent
        property vector2d res: view.res
        property real tau: view.tau
        property variant ids: idTex
        fragmentShader: Qt.resolvedUrl("shaders/facets.frag.qsb")
    }
}
